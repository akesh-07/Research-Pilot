from typing import Any, Dict, List, Optional
from app.schemas.critic import CriticRequest, CriticResponse, HypothesisCritique
from app.schemas.hypothesis import HypothesisItem
from app.schemas.literature import PaperSummary
from app.services.local_llm_service import local_llm_service
from app.core.logging import logger


class CriticAgent:
    """
    Stage 5 (Critic & Evidence Agent) in the ResearchPilot architecture.

    Evaluates each candidate hypothesis against retrieved literature and domain
    constraints across seven rigorous dimensions:
      - Scientific Plausibility
      - Supporting Evidence
      - Contradicting Evidence
      - Novelty Check
      - Assumption Checking
      - Testability
      - Identified Weaknesses (plus Evidence Gaps & Recommended Mitigations)
    """

    MAX_LITERATURE_CHARS = 5500

    def __init__(self):
        """Initialize batch and single-hypothesis critique prompts."""
        self.batch_critique_prompt = """You are the Critic & Evidence Agent of ResearchPilot, an autonomous multi-agent AI system strictly specialized in pharmaceutical, biomedical, and computational drug discovery.

CRITICAL EVALUATION DIRECTIVE:
Critically interrogate every proposed hypothesis against the literature evidence, target druggability, off-target toxicity/ADMET constraints, and scientific rigor for:
- Research Question: "{research_question}"
- Therapeutic Goals: "{goals}"
- Pharmacological Constraints: "{constraints}"
- Assigned Supervisor Task: "{supervisor_task}"

LITERATURE SYNTHESIS:
{literature_synthesis}

LITERATURE EVIDENCE:
{literature_context}

CANDIDATE HYPOTHESES TO CRITIQUE ({n_hypotheses} total):
{hypotheses_block}

For EACH hypothesis, evaluate concisely (1-2 crisp sentences per text field, 1-3 short items per list) so the full JSON remains compact and valid:
1. summary (2-3 sentence combined evaluation covering scientific plausibility, novelty relative to cited literature, and experimental/computational testability within constraints)
2. supporting_evidence (cite provided paper titles/metrics; never invent fake citations)
3. contradicting_evidence (conflicting results, translational barriers, or missing proof)
4. assumption_checking (implicit assumptions and whether evidence supports them)
5. weaknesses (biochemical, selectivity, PK/ADMET, or clinical liabilities)
Plus: verdict ("Strongly Supported", "Moderately Supported", "Speculative / High Risk", or "Weak / Refuted"), overall_score (0.0 to 1.0), evidence_gaps, and recommended_mitigations.

Return valid JSON ONLY:
{{
  "overall_critique_summary": "2-3 sentence executive verdict comparing the hypotheses and identifying the strongest lead direction.",
  "critiques": [
    {{
      "hypothesis_id": "H1",
      "hypothesis_title": "Title",
      "verdict": "Strongly Supported",
      "overall_score": 0.84,
      "summary": "2-3 sentence combined assessment of scientific plausibility, novelty, and testability.",
      "supporting_evidence": ["Evidence 1 citing paper"],
      "contradicting_evidence": ["Counter-evidence or limitation 1"],
      "assumption_checking": ["Assumption 1: status/validity"],
      "weaknesses": ["Weakness or ADMET/toxicity risk 1"],
      "evidence_gaps": ["Missing validation data 1"],
      "recommended_mitigations": ["Actionable mitigation 1"]
    }}
  ]
}}"""

        self.single_critique_prompt = """You are the Critic & Evidence Agent of ResearchPilot, strictly specialized in pharmaceutical and biomedical drug discovery.

Research Question: "{research_question}"
Therapeutic Goals: "{goals}"
Pharmacological Constraints: "{constraints}"

Literature Context:
{literature_synthesis}
{literature_context}

Evaluate THIS single hypothesis rigorously across plausibility, novelty, testability, evidence, assumptions, and weaknesses:
- ID: {hypothesis_id}
- Title: {hypothesis_title}
- Perspective: {perspective}
- Statement: {statement}
- Mechanistic Rationale: {mechanistic_rationale}
- Claimed Evidence: {evidence_basis}
- Testable Predictions: {testable_predictions}
- Initial Risks: {potential_risks}

Return valid JSON ONLY (keep fields concise):
{{
  "hypothesis_id": "{hypothesis_id}",
  "hypothesis_title": "{hypothesis_title}",
  "verdict": "Strongly Supported | Moderately Supported | Speculative / High Risk | Weak / Refuted",
  "overall_score": 0.8,
  "summary": "2-3 sentence combined assessment of scientific plausibility, novelty, and testability.",
  "supporting_evidence": ["Supporting evidence point"],
  "contradicting_evidence": ["Contradicting evidence or limitation"],
  "assumption_checking": ["Key assumption and validity check"],
  "weaknesses": ["Key scientific/ADMET/selectivity weakness"],
  "evidence_gaps": ["Specific missing evidence"],
  "recommended_mitigations": ["Concrete mitigation step"]
}}"""

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _ensure_str_list(value: Any) -> List[str]:
        """Coerce an arbitrary LLM field into a list of non-empty strings."""
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        return [str(value).strip()]

    @staticmethod
    def _normalize_score(value: Any) -> Optional[float]:
        """Clamp score to [0.0, 1.0], converting 0-100 percentages if needed."""
        if value is None:
            return None
        try:
            score = float(value)
        except (TypeError, ValueError):
            return None
        if score > 1.0 and score <= 100.0:
            score = score / 100.0
        return round(max(0.0, min(1.0, score)), 2)

    @staticmethod
    def _derive_verdict(overall_score: float, raw_verdict: Any) -> str:
        """Return explicit verdict or map overall_score to a standard verdict tier."""
        verdict = str(raw_verdict or "").strip()
        if verdict:
            return verdict
        if overall_score >= 0.8:
            return "Strongly Supported"
        if overall_score >= 0.6:
            return "Moderately Supported"
        if overall_score >= 0.4:
            return "Speculative / High Risk"
        return "Weak / Refuted"

    def _build_literature_context(self, papers: List[PaperSummary]) -> str:
        """Format literature summaries within MAX_LITERATURE_CHARS for critic prompts."""
        if not papers:
            return "No external or uploaded literature summaries were provided."

        blocks: List[str] = []
        used_chars = 0
        for idx, paper in enumerate(papers, start=1):
            label = paper.title or paper.filename or f"Paper {idx}"
            source_tag = (paper.source or paper.source_type or "document").upper()
            year_part = f" ({paper.year})" if paper.year else ""
            points_text = "\n".join(f"  * {pt}" for pt in (paper.important_points or [])[:3])
            block = f"[{idx}] {label}{year_part} [{source_tag}]\nSummary: {paper.summary[:600]}\n"
            if points_text:
                block += f"Key Points:\n{points_text}\n"

            if used_chars + len(block) > self.MAX_LITERATURE_CHARS and blocks:
                blocks.append(f"...[{len(papers) - idx + 1} additional paper(s) omitted for context budget]...")
                break

            blocks.append(block)
            used_chars += len(block)

        return "\n".join(blocks)

    @staticmethod
    def _build_hypotheses_block(hypotheses: List[HypothesisItem]) -> str:
        """Format candidate hypotheses into a compact prompt block for batch evaluation."""
        blocks: List[str] = []
        for h in hypotheses:
            evidence_str = "; ".join(h.evidence_basis[:3]) if h.evidence_basis else "None listed"
            preds_str = "; ".join(h.testable_predictions[:3]) if h.testable_predictions else "None listed"
            risks_str = "; ".join(h.potential_risks[:3]) if h.potential_risks else "None listed"
            blocks.append(
                f"=== {h.id}: {h.title} ({h.perspective}) ===\n"
                f"Statement: {h.statement}\n"
                f"Mechanistic Rationale: {h.mechanistic_rationale}\n"
                f"Claimed Evidence: {evidence_str}\n"
                f"Predictions: {preds_str}\n"
                f"Initial Risks: {risks_str}\n"
            )
        return "\n".join(blocks)

    def _parse_critique_item(
        self, raw: Dict[str, Any], fallback_hyp: HypothesisItem
    ) -> HypothesisCritique:
        """Normalize scores, combine legacy fields into summary if needed, and build HypothesisCritique."""
        plausibility_score = self._normalize_score(raw.get("plausibility_score"))
        novelty_score = self._normalize_score(raw.get("novelty_score"))
        testability_score = self._normalize_score(raw.get("testability_score"))

        overall_score = self._normalize_score(raw.get("overall_score"))
        if overall_score is None:
            # Average legacy sub-scores when overall_score is omitted
            sub_scores = [
                s for s in (plausibility_score, novelty_score, testability_score) if s is not None
            ]
            overall_score = round(sum(sub_scores) / len(sub_scores), 2) if sub_scores else 0.65

        scientific_plausibility = str(raw.get("scientific_plausibility") or "").strip()
        novelty_check = str(raw.get("novelty_check") or "").strip()
        testability = str(raw.get("testability") or "").strip()
        combined_summary = str(raw.get("summary") or "").strip()
        if not combined_summary:
            parts = [p for p in (scientific_plausibility, novelty_check, testability) if p]
            combined_summary = " ".join(parts) if parts else "Evaluation summary not explicitly detailed."

        return HypothesisCritique(
            hypothesis_id=str(raw.get("hypothesis_id") or fallback_hyp.id),
            hypothesis_title=str(raw.get("hypothesis_title") or fallback_hyp.title),
            verdict=self._derive_verdict(overall_score, raw.get("verdict")),
            overall_score=overall_score,
            summary=combined_summary,
            scientific_plausibility=scientific_plausibility,
            plausibility_score=plausibility_score,
            supporting_evidence=self._ensure_str_list(raw.get("supporting_evidence")),
            contradicting_evidence=self._ensure_str_list(raw.get("contradicting_evidence")),
            novelty_check=novelty_check,
            novelty_score=novelty_score,
            assumption_checking=self._ensure_str_list(raw.get("assumption_checking")),
            testability=testability,
            testability_score=testability_score,
            weaknesses=self._ensure_str_list(raw.get("weaknesses")),
            evidence_gaps=self._ensure_str_list(raw.get("evidence_gaps")),
            recommended_mitigations=self._ensure_str_list(raw.get("recommended_mitigations")),
        )

    def _extract_batch_critiques(
        self, raw: Any, hypotheses: List[HypothesisItem]
    ) -> tuple[Dict[str, HypothesisCritique], str]:
        """Map batch LLM critique output back to each hypothesis by ID or position."""
        summary = ""
        raw_list: Any = []
        if isinstance(raw, dict):
            summary = str(raw.get("overall_critique_summary") or "").strip()
            raw_list = raw.get("critiques")
            if raw_list is None:
                for val in raw.values():
                    if isinstance(val, list):
                        raw_list = val
                        break
        elif isinstance(raw, list):
            raw_list = raw

        if not isinstance(raw_list, list):
            return {}, summary

        hyp_by_id = {h.id: h for h in hypotheses}
        parsed: Dict[str, HypothesisCritique] = {}
        for idx, item in enumerate(raw_list):
            if not isinstance(item, dict):
                continue
            item_id = str(item.get("hypothesis_id") or "").strip()
            target_hyp = hyp_by_id.get(item_id)
            if target_hyp is None and idx < len(hypotheses):
                target_hyp = hypotheses[idx]
            if target_hyp is not None:
                critique = self._parse_critique_item(item, target_hyp)
                parsed[target_hyp.id] = critique
        return parsed, summary

    def _critique_individually(
        self,
        request: CriticRequest,
        hypotheses: List[HypothesisItem],
        literature_context: str,
        synthesis_text: str,
    ) -> List[HypothesisCritique]:
        """Per-hypothesis fallback used when batch critique fails or omits items."""
        critiques: List[HypothesisCritique] = []
        for h in hypotheses:
            prompt = self.single_critique_prompt.format(
                research_question=request.research_question,
                goals=request.goals or "None specified",
                constraints=request.constraints or "None specified",
                literature_synthesis=synthesis_text[:1200],
                literature_context=literature_context[:3200],
                hypothesis_id=h.id,
                hypothesis_title=h.title,
                perspective=h.perspective,
                statement=h.statement,
                mechanistic_rationale=h.mechanistic_rationale,
                evidence_basis="; ".join(h.evidence_basis) or "None cited",
                testable_predictions="; ".join(h.testable_predictions) or "None listed",
                potential_risks="; ".join(h.potential_risks) or "None listed",
            )
            try:
                raw_item = local_llm_service.generate_json_response(
                    prompt, enable_thinking=not request.fast_mode, model=request.model
                )
                if isinstance(raw_item, dict):
                    if "critiques" in raw_item and isinstance(raw_item["critiques"], list) and raw_item["critiques"]:
                        raw_item = raw_item["critiques"][0]
                    critiques.append(self._parse_critique_item(raw_item, h))
            except Exception as exc:
                logger.warning(f"Individual critique failed for {h.id}: {exc}")
        return critiques

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    def process(self, request: CriticRequest) -> CriticResponse:
        """Critique all candidate hypotheses, fill gaps individually, and rank by overall score."""
        if not request.hypotheses:
            return CriticResponse(
                research_question=request.research_question,
                critiques=[],
                ranked_hypothesis_ids=[],
                top_recommended_hypothesis_id=None,
                overall_critique_summary="No candidate hypotheses were provided for evaluation.",
            )

        literature_context = self._build_literature_context(request.literature_summaries)
        synthesis_text = (request.literature_synthesis or "").strip() or "No cross-literature synthesis provided."
        hypotheses_block = self._build_hypotheses_block(request.hypotheses)

        enable_thinking = not request.fast_mode
        logger.info(
            f"CriticAgent evaluating {len(request.hypotheses)} hypothesis/hypotheses "
            f"against {len(request.literature_summaries)} literature source(s) (fast_mode={request.fast_mode})."
        )

        critiques_by_id: Dict[str, HypothesisCritique] = {}
        overall_summary = ""

        # Attempt compact batch critique first
        try:
            prompt = self.batch_critique_prompt.format(
                research_question=request.research_question,
                goals=request.goals or "None specified",
                constraints=request.constraints or "None specified",
                supervisor_task=request.supervisor_task or "Critically evaluate hypotheses against scientific evidence and pharmacological constraints.",
                literature_synthesis=synthesis_text[:1400],
                literature_context=literature_context,
                n_hypotheses=len(request.hypotheses),
                hypotheses_block=hypotheses_block,
            )
            raw_batch = local_llm_service.generate_json_response(
                prompt, enable_thinking=enable_thinking, model=request.model
            )
            critiques_by_id, overall_summary = self._extract_batch_critiques(
                raw_batch, request.hypotheses
            )
        except Exception as exc:
            logger.warning(f"Batch critique failed ({exc}); falling back to individual hypothesis critiques.")

        # Evaluate any hypotheses missing from batch output individually
        missing = [h for h in request.hypotheses if h.id not in critiques_by_id]
        if missing:
            logger.info(f"Critiquing {len(missing)} remaining hypothesis/hypotheses individually.")
            for c in self._critique_individually(
                request, missing, literature_context, synthesis_text
            ):
                critiques_by_id[c.hypothesis_id] = c

        if not critiques_by_id:
            raise ValueError("Failed to generate any valid hypothesis critiques from LLM output.")

        # Preserve original ordering in list, compute deterministic ranking
        ordered_critiques = [
            critiques_by_id[h.id] for h in request.hypotheses if h.id in critiques_by_id
        ]
        ranked = sorted(ordered_critiques, key=lambda c: c.overall_score, reverse=True)
        ranked_ids = [c.hypothesis_id for c in ranked]
        top_id = ranked_ids[0] if ranked_ids else None

        if not overall_summary and top_id:
            top_c = ranked[0]
            overall_summary = (
                f"Evaluated {len(ordered_critiques)} hypotheses across plausibility, evidence, novelty, "
                f"assumptions, testability, and weaknesses. Top-ranked candidate is {top_c.hypothesis_id} "
                f"({top_c.hypothesis_title}) with verdict '{top_c.verdict}' "
                f"(overall score: {round(top_c.overall_score * 100)}%)."
            )

        return CriticResponse(
            research_question=request.research_question,
            critiques=ordered_critiques,
            ranked_hypothesis_ids=ranked_ids,
            top_recommended_hypothesis_id=top_id,
            overall_critique_summary=overall_summary,
        )


critic_agent = CriticAgent()

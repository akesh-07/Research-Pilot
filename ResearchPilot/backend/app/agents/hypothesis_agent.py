from typing import Any, Dict, List, Optional
from app.schemas.hypothesis import (
    CrossPaperConnection,
    HypothesisItem,
    HypothesisRequest,
    HypothesisResponse,
    ResearchGap,
)
from app.schemas.literature import PaperSummary
from app.services.local_llm_service import local_llm_service
from app.core.logging import logger


class HypothesisAgent:
    """
    Stage 4 (Hypothesis Generator Agent) in the ResearchPilot architecture.

    Uses bounded, two-stage LLM reasoning (with per-hypothesis fallback) so local
    models never exceed output token limits:
      1. Identify research gaps & cross-paper connections from literature.
      2. Generate multiple diverse, testable, evidence-grounded hypotheses.
    """

    MAX_LITERATURE_CHARS = 6000
    DEFAULT_PERSPECTIVES = [
        "Scaffold & Binding Optimization",
        "Combination Strategy & Pathway Synergy",
        "Alternative Modality (Allosteric / PROTAC / Biologic)",
        "Computational Modeling & Resistance Mitigation",
        "ADMET & Selectivity Engineering",
        "Biomarker & Translational Validation",
    ]

    def __init__(self):
        """Initialize gap-analysis, batch hypothesis, and single-hypothesis fallback prompts."""
        self.analysis_prompt = """You are the Hypothesis Generator Agent of ResearchPilot, strictly specialized in pharmaceutical and biomedical drug discovery.

Research Question: "{research_question}"
Therapeutic Goals: "{goals}"
Pharmacological Constraints: "{constraints}"

Literature Synthesis:
{literature_synthesis}

Analyzed Literature:
{literature_context}

Task: Identify 2 to 3 concrete research gaps and 2 cross-paper connections strictly relevant to the Research Question. Keep every description concise (1-2 sentences). Cite exact paper titles/filenames from the literature above when available.

Return valid JSON ONLY:
{{
  "overall_reasoning_summary": "2-3 sentence summary of the scientific landscape and opportunity.",
  "research_gaps": [
    {{
      "gap_id": "G1",
      "title": "Short gap title",
      "description": "Concise 1-2 sentence description of the unresolved gap.",
      "supporting_sources": ["Exact paper title or filename"]
    }}
  ],
  "cross_paper_connections": [
    {{
      "connection_id": "C1",
      "theme": "Cross-paper theme",
      "papers_involved": ["Paper A", "Paper B"],
      "insight": "Concise 1-2 sentence actionable insight linking these papers."
    }}
  ]
}}"""

        self.hypotheses_prompt = """You are the Hypothesis Generator Agent of ResearchPilot, strictly specialized in pharmaceutical and biomedical drug discovery.

Research Question: "{research_question}"
Therapeutic Goals: "{goals}"
Pharmacological Constraints: "{constraints}"
Supervisor Task: "{supervisor_task}"

Identified Gaps & Cross-Paper Insights:
{gaps_and_connections}

Literature Summary:
{literature_synthesis}
{literature_context}

Task: Generate exactly {num_hypotheses} diverse, testable drug discovery hypotheses from distinct scientific perspectives (e.g., Scaffold & Binding Optimization, Combination Strategy, Alternative Modality, Computational / Resistance Mitigation).
- Ground each hypothesis in the provided literature without inventing fake citations.
- Keep each text field crisp and concise (1-2 sentences) so the full JSON fits cleanly.
- Set "is_primary": true for the single strongest hypothesis and false for the rest.

Return valid JSON ONLY:
{{
  "hypotheses": [
    {{
      "id": "H1",
      "title": "Concise title",
      "statement": "Clear, falsifiable 1-2 sentence hypothesis statement.",
      "perspective": "Scientific angle",
      "is_primary": true,
      "mechanistic_rationale": "1-2 sentence biochemical/pharmacological rationale.",
      "evidence_basis": ["1 short evidence citation from provided papers"],
      "addressed_gap": "G1",
      "cross_paper_synthesis": "1 sentence linking multiple findings.",
      "testable_predictions": ["Measurable prediction 1", "Measurable prediction 2"],
      "potential_risks": ["Key risk or assumption 1"],
      "confidence_score": 0.85
    }}
  ]
}}"""

        self.single_hypothesis_prompt = """You are the Hypothesis Generator Agent of ResearchPilot, strictly specialized in pharmaceutical drug discovery.

Research Question: "{research_question}"
Therapeutic Goals: "{goals}"
Pharmacological Constraints: "{constraints}"
Target Perspective: "{perspective}"

Key Context:
{gaps_and_connections}
{literature_synthesis}

Generate ONE concise, testable drug discovery hypothesis from the "{perspective}" perspective.
Return valid JSON ONLY:
{{
  "id": "{hypothesis_id}",
  "title": "Concise title",
  "statement": "Clear, falsifiable 1-2 sentence hypothesis statement.",
  "perspective": "{perspective}",
  "is_primary": {is_primary_json},
  "mechanistic_rationale": "1-2 sentence biochemical rationale.",
  "evidence_basis": ["Short evidence point"],
  "addressed_gap": "G1",
  "cross_paper_synthesis": "1 sentence synthesis.",
  "testable_predictions": ["Measurable prediction 1", "Measurable prediction 2"],
  "potential_risks": ["Key risk 1"],
  "confidence_score": 0.8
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
    def _normalize_confidence(value: Any) -> Optional[float]:
        """Clamp confidence scores to [0.0, 1.0], converting 0-100 percentages if needed."""
        if value is None:
            return None
        try:
            score = float(value)
        except (TypeError, ValueError):
            return None
        # Normalize percentage-style scores (e.g., 85 -> 0.85)
        if score > 1.0 and score <= 100.0:
            score = score / 100.0
        return round(max(0.0, min(1.0, score)), 2)

    def _build_literature_context(self, papers: List[PaperSummary]) -> str:
        """Format uploaded and web-discovered papers within a compact token budget."""
        if not papers:
            return (
                "No uploaded or web-discovered literature summaries were provided. "
                "Base analysis directly on the research question, goals, and constraints."
            )

        blocks: List[str] = []
        used_chars = 0
        for idx, paper in enumerate(papers, start=1):
            label = paper.title or paper.filename or f"Paper {idx}"
            source_tag = (paper.source or paper.source_type or "document").upper()
            year_part = f" ({paper.year})" if paper.year else ""
            points_text = "\n".join(f"  * {pt}" for pt in (paper.important_points or [])[:3])
            block = (
                f"[{idx}] {label}{year_part} [{source_tag}]\n"
                f"Summary: {paper.summary[:650]}\n"
            )
            if points_text:
                block += f"Key Points:\n{points_text}\n"

            if used_chars + len(block) > self.MAX_LITERATURE_CHARS and blocks:
                blocks.append(f"...[{len(papers) - idx + 1} additional paper(s) omitted for context budget]...")
                break

            blocks.append(block)
            used_chars += len(block)

        return "\n".join(blocks)

    @staticmethod
    def _format_gaps_and_connections(
        gaps: List[ResearchGap], connections: List[CrossPaperConnection]
    ) -> str:
        """Render extracted gaps and cross-paper insights as compact bullet lines."""
        lines: List[str] = []
        for g in gaps:
            lines.append(f"- {g.gap_id} ({g.title}): {g.description}")
        for c in connections:
            lines.append(f"- {c.connection_id} ({c.theme}): {c.insight}")
        return "\n".join(lines) if lines else "None pre-extracted; derive directly from literature."

    def _parse_gaps(self, raw_gaps: Any) -> List[ResearchGap]:
        """Parse raw LLM gap objects into validated ResearchGap models."""
        if not isinstance(raw_gaps, list):
            return []
        gaps: List[ResearchGap] = []
        for idx, g in enumerate(raw_gaps, start=1):
            if isinstance(g, dict):
                gaps.append(
                    ResearchGap(
                        gap_id=str(g.get("gap_id") or f"G{idx}"),
                        title=str(g.get("title") or f"Research Gap {idx}"),
                        description=str(g.get("description") or "").strip(),
                        supporting_sources=self._ensure_str_list(g.get("supporting_sources")),
                    )
                )
        return gaps

    def _parse_connections(self, raw_conns: Any) -> List[CrossPaperConnection]:
        """Parse raw LLM connection objects into validated CrossPaperConnection models."""
        if not isinstance(raw_conns, list):
            return []
        connections: List[CrossPaperConnection] = []
        for idx, c in enumerate(raw_conns, start=1):
            if isinstance(c, dict):
                connections.append(
                    CrossPaperConnection(
                        connection_id=str(c.get("connection_id") or f"C{idx}"),
                        theme=str(c.get("theme") or f"Cross-Paper Theme {idx}"),
                        papers_involved=self._ensure_str_list(c.get("papers_involved")),
                        insight=str(c.get("insight") or "").strip(),
                    )
                )
        return connections

    def _parse_hypothesis_item(self, h: Dict[str, Any], idx: int) -> HypothesisItem:
        """Convert one raw hypothesis dict into a normalized HypothesisItem."""
        return HypothesisItem(
            id=str(h.get("id") or f"H{idx}"),
            title=str(h.get("title") or f"Hypothesis {idx}"),
            statement=str(h.get("statement") or "").strip(),
            perspective=str(h.get("perspective") or "Drug Discovery Hypothesis"),
            is_primary=bool(h.get("is_primary", False)),
            mechanistic_rationale=str(h.get("mechanistic_rationale") or "").strip(),
            evidence_basis=self._ensure_str_list(h.get("evidence_basis")),
            addressed_gap=str(h["addressed_gap"]).strip() if h.get("addressed_gap") else None,
            cross_paper_synthesis=(
                str(h["cross_paper_synthesis"]).strip()
                if h.get("cross_paper_synthesis")
                else None
            ),
            testable_predictions=self._ensure_str_list(h.get("testable_predictions")),
            potential_risks=self._ensure_str_list(h.get("potential_risks")),
            confidence_score=self._normalize_confidence(h.get("confidence_score")),
        )

    def _normalize_hypotheses_list(self, raw: Any) -> List[HypothesisItem]:
        """Extract and parse the hypothesis array from dict-wrapped or bare list LLM output."""
        if isinstance(raw, dict):
            raw_hyps = raw.get("hypotheses")
            if raw_hyps is None:
                for val in raw.values():
                    if isinstance(val, list):
                        raw_hyps = val
                        break
        elif isinstance(raw, list):
            raw_hyps = raw
        else:
            raw_hyps = []

        if not isinstance(raw_hyps, list):
            return []

        return [
            self._parse_hypothesis_item(h, idx)
            for idx, h in enumerate(raw_hyps, start=1)
            if isinstance(h, dict)
        ]

    def _generate_hypotheses_individually(
        self,
        request: HypothesisRequest,
        num_hypotheses: int,
        gaps_and_connections: str,
        synthesis_text: str,
    ) -> List[HypothesisItem]:
        """Per-hypothesis fallback used if the batch JSON response is truncated or invalid."""
        hypotheses: List[HypothesisItem] = []
        for idx in range(num_hypotheses):
            perspective = self.DEFAULT_PERSPECTIVES[idx % len(self.DEFAULT_PERSPECTIVES)]
            prompt = self.single_hypothesis_prompt.format(
                research_question=request.research_question,
                goals=request.goals or "None specified",
                constraints=request.constraints or "None specified",
                perspective=perspective,
                gaps_and_connections=gaps_and_connections,
                literature_synthesis=synthesis_text[:1000],
                hypothesis_id=f"H{idx + 1}",
                is_primary_json="true" if idx == 0 else "false",
            )
            try:
                raw_item = local_llm_service.generate_json_response(
                    prompt, enable_thinking=not request.fast_mode, model=request.model
                )
                if isinstance(raw_item, dict):
                    if "hypotheses" in raw_item and isinstance(raw_item["hypotheses"], list) and raw_item["hypotheses"]:
                        raw_item = raw_item["hypotheses"][0]
                    hypotheses.append(self._parse_hypothesis_item(raw_item, idx + 1))
            except Exception as exc:
                logger.warning(f"Individual hypothesis fallback failed for H{idx + 1}: {exc}")
        return hypotheses

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    def process(self, request: HypothesisRequest) -> HypothesisResponse:
        """Extract gaps/connections from literature and generate diverse, testable hypotheses."""
        num_hypotheses = request.num_hypotheses or 4
        enable_thinking = not request.fast_mode
        literature_context = self._build_literature_context(request.literature_summaries)
        synthesis_text = (request.literature_synthesis or "").strip() or "No cross-literature synthesis provided."

        logger.info(
            f"HypothesisAgent generating {num_hypotheses} hypotheses from "
            f"{len(request.literature_summaries)} paper(s) (fast_mode={request.fast_mode})."
        )

        # Stage 1: Research Gaps & Cross-Paper Connections (small, bounded JSON call)
        gaps: List[ResearchGap] = []
        connections: List[CrossPaperConnection] = []
        overall_summary = ""
        try:
            analysis_prompt = self.analysis_prompt.format(
                research_question=request.research_question,
                goals=request.goals or "None specified",
                constraints=request.constraints or "None specified",
                literature_synthesis=synthesis_text[:1800],
                literature_context=literature_context,
            )
            raw_analysis = local_llm_service.generate_json_response(
                analysis_prompt, enable_thinking=enable_thinking, model=request.model
            )
            if isinstance(raw_analysis, dict):
                gaps = self._parse_gaps(raw_analysis.get("research_gaps"))
                connections = self._parse_connections(raw_analysis.get("cross_paper_connections"))
                overall_summary = str(raw_analysis.get("overall_reasoning_summary") or "").strip()
        except Exception as exc:
            logger.warning(f"Hypothesis gap/connection extraction failed, continuing to hypotheses: {exc}")

        # Stage 2: Diverse Hypotheses Generation (with per-hypothesis fallback)
        gaps_and_connections = self._format_gaps_and_connections(gaps, connections)
        hypotheses: List[HypothesisItem] = []
        try:
            hyp_prompt = self.hypotheses_prompt.format(
                research_question=request.research_question,
                goals=request.goals or "None specified",
                constraints=request.constraints or "None specified",
                supervisor_task=request.supervisor_task or "Generate testable, evidence-based drug discovery hypotheses.",
                gaps_and_connections=gaps_and_connections,
                literature_synthesis=synthesis_text[:1500],
                literature_context=literature_context[:3500],
                num_hypotheses=num_hypotheses,
            )
            raw_hyps = local_llm_service.generate_json_response(
                hyp_prompt, enable_thinking=enable_thinking, model=request.model
            )
            hypotheses = self._normalize_hypotheses_list(raw_hyps)
        except Exception as exc:
            logger.warning(f"Batch hypothesis generation failed ({exc}); falling back to individual calls.")

        if not hypotheses:
            hypotheses = self._generate_hypotheses_individually(
                request=request,
                num_hypotheses=num_hypotheses,
                gaps_and_connections=gaps_and_connections,
                synthesis_text=synthesis_text,
            )

        if not hypotheses:
            raise ValueError("Failed to generate any valid hypotheses from LLM output.")

        # Guarantee at least one primary hypothesis
        if not any(h.is_primary for h in hypotheses):
            best_idx = max(
                range(len(hypotheses)),
                key=lambda i: hypotheses[i].confidence_score or 0.0,
            )
            hypotheses[best_idx].is_primary = True

        if not overall_summary:
            overall_summary = (
                f"Generated {len(hypotheses)} evidence-grounded hypotheses across "
                f"{len(gaps)} identified research gap(s) and {len(connections)} cross-paper connection(s) "
                f"for '{request.research_question}'."
            )

        return HypothesisResponse(
            research_question=request.research_question,
            research_gaps=gaps,
            cross_paper_connections=connections,
            hypotheses=hypotheses,
            overall_reasoning_summary=overall_summary,
        )


hypothesis_agent = HypothesisAgent()

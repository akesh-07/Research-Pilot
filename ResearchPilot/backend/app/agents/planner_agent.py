from typing import Any, Dict, List, Optional
from app.schemas.critic import HypothesisCritique
from app.schemas.hypothesis import HypothesisItem
from app.schemas.literature import PaperSummary
from app.schemas.planner import (
    DetailedResearchPlan,
    PlanPhase,
    PlannerRequest,
    PlannerResponse,
    RefinedHypothesis,
)
from app.services.local_llm_service import local_llm_service
from app.core.logging import logger


class PlannerAgent:
    """
    Stage 6 (Refinement & Research Planner Agent) in the ResearchPilot architecture.

    Uses bounded, two-stage LLM reasoning:
      1. Refine hypotheses by incorporating Critic & Evidence feedback, weaknesses,
         and supporting/contradicting literature evidence.
      2. Construct an actionable Detailed Research Plan (objectives, methodology phases,
         required resources, expected results, interpretation guide, timeline, and next steps).
    """

    MAX_CONTEXT_CHARS = 4500
    # Feature toggle: set to True to re-enable Stage 2 final research plan generation.
    ENABLE_RESEARCH_PLAN_GENERATION = False

    def __init__(self):
        """Initialize batch refinement, single refinement, and research plan prompts."""
        self.refine_batch_prompt = """You are the Refinement & Research Planner Agent of ResearchPilot, strictly specialized in pharmaceutical, biomedical, and computational drug discovery.

Research Question: "{research_question}"
Therapeutic Goals: "{goals}"
Pharmacological Constraints: "{constraints}"
Supervisor Task: "{supervisor_task}"
Top Recommended Hypothesis ID: "{top_id}"

CANDIDATE HYPOTHESES & CRITIC FEEDBACK:
{hypotheses_with_critiques}

LITERATURE SYNTHESIS:
{literature_synthesis}

Task: Refine each hypothesis above by directly resolving the Critic's identified weaknesses, addressing evidence gaps, and integrating supporting/contradicting evidence.
- Keep each text field concise (1-2 crisp sentences) and lists to 1-3 short items so the JSON remains compact.
- Set "is_primary_refined": true ONLY for the strongest refined hypothesis (typically "{top_id}" unless another is stronger after refinement).

Return valid JSON ONLY:
{{
  "overall_summary": "2-3 sentence summary explaining how critic feedback shaped the refined hypotheses and research strategy.",
  "refined_hypotheses": [
    {{
      "hypothesis_id": "H1",
      "original_title": "Original title",
      "refined_title": "Refined title",
      "refined_statement": "Sharper, falsifiable 1-2 sentence refined hypothesis incorporating mitigations and constraints.",
      "refinement_rationale": "1-2 sentences explaining how weaknesses and evidence gaps were resolved.",
      "critic_feedback_addressed": ["Weakness or gap addressed 1", "Mitigation integrated 2"],
      "evidence_integration": ["Key literature or assay evidence integrated"],
      "is_primary_refined": true,
      "updated_confidence": 0.90
    }}
  ]
}}"""

        self.single_refine_prompt = """You are the Refinement & Research Planner Agent of ResearchPilot, strictly specialized in pharmaceutical drug discovery.

Research Question: "{research_question}"
Goals: "{goals}"
Constraints: "{constraints}"

Refine THIS hypothesis using its Critic feedback:
{hypothesis_detail}

Return valid JSON ONLY (concise 1-2 sentences per field):
{{
  "hypothesis_id": "{hypothesis_id}",
  "original_title": "{original_title}",
  "refined_title": "Refined title",
  "refined_statement": "Sharper falsifiable statement addressing critic weaknesses.",
  "refinement_rationale": "How critic weaknesses and evidence gaps are resolved.",
  "critic_feedback_addressed": ["Weakness addressed"],
  "evidence_integration": ["Literature evidence integrated"],
  "is_primary_refined": {is_primary_json},
  "updated_confidence": 0.85
}}"""

        self.plan_prompt = """You are the Refinement & Research Planner Agent of ResearchPilot, strictly specialized in pharmaceutical, biomedical, and computational drug discovery.

Research Question: "{research_question}"
Therapeutic Goals: "{goals}"
Pharmacological Constraints: "{constraints}"
Compilation Task: "{compilation_task}"

PRIMARY REFINED HYPOTHESIS:
{primary_refined_block}

SECONDARY / BACKUP REFINED HYPOTHESES:
{secondary_refined_block}

LITERATURE & EVIDENCE CONTEXT:
{literature_brief}

Task: Create a comprehensive, actionable Detailed Research Plan to test and validate the primary refined hypothesis while obeying all constraints.
Include 3 to 4 sequential methodology phases (e.g., Phase 1: In Silico Modeling & Design, Phase 2: Lead Synthesis / Optimization, Phase 3: Biochemical & Cellular Validation, Phase 4: ADMET, PK/PD & Resistance Profiling), required resources, quantitative expected results, interpretation & go/no-go criteria, timeline summary, risk mitigations, and immediate next steps.
Keep every field crisp and concrete (avoid fluff) so the complete JSON stays concise and valid.

Return valid JSON ONLY:
{{
  "plan_title": "Actionable Drug Discovery Research Plan: <Specific Target/Objective>",
  "objective": "2 sentence overarching experimental and therapeutic objective.",
  "primary_hypothesis": "Exact refined primary hypothesis statement.",
  "timeline_summary": "Concise total duration and phase breakdown (e.g., 24-week 4-phase translational plan).",
  "methodology_phases": [
    {{
      "phase_id": "P1",
      "phase_name": "Phase name",
      "timeline": "Weeks 1-6",
      "methods": ["Concrete computational or wet-lab method 1", "Method 2"],
      "assays_or_tools": ["Specific software, PDB, or assay name"],
      "deliverables": ["Concrete milestone deliverable"],
      "success_criteria": "Quantitative go/no-go criterion (e.g., IC50 < 5 nM, Z' >= 0.5)."
    }}
  ],
  "required_resources": ["Computational tools, datasets, assays, and lab capabilities needed"],
  "expected_results": ["Quantitative expected outcome 1", "Expected outcome 2"],
  "interpretation_guide": "How to interpret positive vs. negative/ambiguous assay outcomes and trigger backup hypotheses or go/no-go pivots.",
  "next_steps": ["Immediate step 1 (Week 1)", "Immediate step 2 (Week 2)", "Step 3"],
  "risk_mitigations": ["Key technical/ADMET risk and concrete fallback plan"]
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
        """Clamp updated confidence score to [0.0, 1.0], normalizing percentages."""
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
    def _build_hyp_critique_blocks(
        hypotheses: List[HypothesisItem],
        critiques_by_id: Dict[str, HypothesisCritique],
    ) -> str:
        """Pair each hypothesis with its critic weaknesses, gaps, and mitigations."""
        blocks: List[str] = []
        for h in hypotheses:
            c = critiques_by_id.get(h.id)
            if c:
                weaknesses = "; ".join(c.weaknesses[:3]) or "None listed"
                gaps = "; ".join(c.evidence_gaps[:2]) or "None listed"
                mitigations = "; ".join(c.recommended_mitigations[:3]) or "None listed"
                support = "; ".join(c.supporting_evidence[:2]) or "None cited"
                contra = "; ".join(c.contradicting_evidence[:2]) or "None cited"
                blocks.append(
                    f"=== {h.id}: {h.title} (Verdict: {c.verdict} | Score: {c.overall_score}) ===\n"
                    f"Statement: {h.statement}\n"
                    f"Supporting Evidence: {support}\n"
                    f"Contradicting Evidence: {contra}\n"
                    f"Weaknesses: {weaknesses}\n"
                    f"Evidence Gaps: {gaps}\n"
                    f"Recommended Mitigations: {mitigations}\n"
                )
            else:
                blocks.append(
                    f"=== {h.id}: {h.title} ===\n"
                    f"Statement: {h.statement}\n"
                    f"Mechanistic Rationale: {h.mechanistic_rationale}\n"
                    f"Initial Risks: {'; '.join(h.potential_risks[:2]) or 'None listed'}\n"
                )
        return "\n".join(blocks)

    @staticmethod
    def _build_literature_brief(
        papers: List[PaperSummary], synthesis: str
    ) -> str:
        """Summarize synthesis and top 5 papers into a compact Stage 2 plan prompt context."""
        lines: List[str] = []
        if synthesis:
            lines.append(f"Synthesis: {synthesis[:1200]}")
        for idx, p in enumerate(papers[:5], start=1):
            label = p.title or p.filename or f"Paper {idx}"
            lines.append(f"[{idx}] {label}: {p.summary[:300]}")
        return "\n".join(lines) if lines else "No additional literature summaries provided."

    def _parse_refined_item(
        self, raw: Dict[str, Any], fallback_hyp: HypothesisItem
    ) -> RefinedHypothesis:
        """Build a validated RefinedHypothesis with safe fallbacks from the original hypothesis."""
        return RefinedHypothesis(
            hypothesis_id=str(raw.get("hypothesis_id") or fallback_hyp.id),
            original_title=str(raw.get("original_title") or fallback_hyp.title),
            refined_title=str(raw.get("refined_title") or fallback_hyp.title),
            refined_statement=str(
                raw.get("refined_statement") or fallback_hyp.statement
            ).strip(),
            refinement_rationale=str(
                raw.get("refinement_rationale")
                or "Refined to incorporate critic feedback and domain constraints."
            ).strip(),
            critic_feedback_addressed=self._ensure_str_list(
                raw.get("critic_feedback_addressed")
            ),
            evidence_integration=self._ensure_str_list(raw.get("evidence_integration")),
            is_primary_refined=bool(raw.get("is_primary_refined", False)),
            updated_confidence=self._normalize_confidence(raw.get("updated_confidence")),
        )

    def _extract_refined_batch(
        self, raw: Any, hypotheses: List[HypothesisItem]
    ) -> tuple[Dict[str, RefinedHypothesis], str]:
        """Match batch-refined hypotheses back to input IDs or positional fallback."""
        summary = ""
        raw_list: Any = []
        if isinstance(raw, dict):
            summary = str(raw.get("overall_summary") or "").strip()
            raw_list = raw.get("refined_hypotheses")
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
        parsed: Dict[str, RefinedHypothesis] = {}
        for idx, item in enumerate(raw_list):
            if not isinstance(item, dict):
                continue
            item_id = str(item.get("hypothesis_id") or "").strip()
            target_hyp = hyp_by_id.get(item_id)
            if target_hyp is None and idx < len(hypotheses):
                target_hyp = hypotheses[idx]
            if target_hyp is not None:
                refined = self._parse_refined_item(item, target_hyp)
                parsed[target_hyp.id] = refined
        return parsed, summary

    def _refine_individually(
        self,
        request: PlannerRequest,
        hypotheses: List[HypothesisItem],
        critiques_by_id: Dict[str, HypothesisCritique],
        top_id: str,
    ) -> List[RefinedHypothesis]:
        """Refine missing hypotheses one by one, falling back deterministically on LLM failure."""
        refined_list: List[RefinedHypothesis] = []
        for h in hypotheses:
            detail = self._build_hyp_critique_blocks([h], critiques_by_id)
            prompt = self.single_refine_prompt.format(
                research_question=request.research_question,
                goals=request.goals or "None specified",
                constraints=request.constraints or "None specified",
                hypothesis_detail=detail,
                hypothesis_id=h.id,
                original_title=h.title,
                is_primary_json="true" if h.id == top_id else "false",
            )
            try:
                raw_item = local_llm_service.generate_json_response(
                    prompt, enable_thinking=not request.fast_mode, model=request.model
                )
                if isinstance(raw_item, dict):
                    if (
                        "refined_hypotheses" in raw_item
                        and isinstance(raw_item["refined_hypotheses"], list)
                        and raw_item["refined_hypotheses"]
                    ):
                        raw_item = raw_item["refined_hypotheses"][0]
                    refined_list.append(self._parse_refined_item(raw_item, h))
            except Exception as exc:
                logger.warning(f"Individual hypothesis refinement failed for {h.id}: {exc}")
                # Safe deterministic fallback preserving the hypothesis + critic mitigations
                c = critiques_by_id.get(h.id)
                refined_list.append(
                    RefinedHypothesis(
                        hypothesis_id=h.id,
                        original_title=h.title,
                        refined_title=h.title,
                        refined_statement=h.statement,
                        refinement_rationale="Preserved original hypothesis with critic mitigations queued.",
                        critic_feedback_addressed=c.recommended_mitigations if c else [],
                        evidence_integration=h.evidence_basis[:2],
                        is_primary_refined=(h.id == top_id),
                        updated_confidence=c.overall_score if c else h.confidence_score,
                    )
                )
        return refined_list

    def _parse_research_plan(
        self,
        raw: Any,
        request: PlannerRequest,
        primary_refined: Optional[RefinedHypothesis],
    ) -> DetailedResearchPlan:
        """Parse Stage 2 LLM JSON into a DetailedResearchPlan with phase defaults."""
        if not isinstance(raw, dict):
            raise ValueError("LLM returned non-object JSON for research plan.")

        raw_phases = raw.get("methodology_phases") or []
        if not isinstance(raw_phases, list):
            raw_phases = []

        phases: List[PlanPhase] = []
        for idx, p in enumerate(raw_phases, start=1):
            if not isinstance(p, dict):
                continue
            phases.append(
                PlanPhase(
                    phase_id=str(p.get("phase_id") or f"P{idx}"),
                    phase_name=str(p.get("phase_name") or f"Phase {idx}"),
                    timeline=str(p.get("timeline") or f"Phase {idx}"),
                    methods=self._ensure_str_list(p.get("methods")),
                    assays_or_tools=self._ensure_str_list(p.get("assays_or_tools")),
                    deliverables=self._ensure_str_list(p.get("deliverables")),
                    success_criteria=str(p.get("success_criteria") or "").strip(),
                )
            )

        default_hyp = (
            primary_refined.refined_statement
            if primary_refined
            else request.research_question
        )

        return DetailedResearchPlan(
            plan_title=str(
                raw.get("plan_title") or f"Research Plan: {request.research_question}"
            ).strip(),
            objective=str(
                raw.get("objective")
                or request.goals
                or f"Validate therapeutic strategy for {request.research_question}."
            ).strip(),
            primary_hypothesis=str(
                raw.get("primary_hypothesis") or default_hyp
            ).strip(),
            methodology_phases=phases,
            required_resources=self._ensure_str_list(raw.get("required_resources")),
            expected_results=self._ensure_str_list(raw.get("expected_results")),
            interpretation_guide=str(
                raw.get("interpretation_guide")
                or "Evaluate assay endpoints against success criteria; advance hits meeting potency/selectivity thresholds or pivot to secondary refined hypotheses."
            ).strip(),
            next_steps=self._ensure_str_list(raw.get("next_steps")),
            timeline_summary=str(raw.get("timeline_summary") or "").strip(),
            risk_mitigations=self._ensure_str_list(raw.get("risk_mitigations")),
        )

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    def process(self, request: PlannerRequest) -> PlannerResponse:
        """Refine hypotheses from critic feedback and build a research plan if enabled."""
        enable_thinking = not request.fast_mode
        critiques_by_id = {c.hypothesis_id: c for c in request.critiques}
        synthesis_text = (request.literature_synthesis or "").strip() or "No literature synthesis provided."
        top_id = request.top_recommended_hypothesis_id or (
            request.hypotheses[0].id if request.hypotheses else "H1"
        )

        logger.info(
            f"PlannerAgent refining {len(request.hypotheses)} hypothesis/hypotheses "
            f"and building research plan (fast_mode={request.fast_mode})."
        )

        # Stage 1: Hypothesis Refinement
        refined_hypotheses: List[RefinedHypothesis] = []
        overall_summary = ""

        if request.hypotheses:
            # Order hypotheses with top recommended first, cap to 4 to keep prompt compact
            sorted_hyps = sorted(
                request.hypotheses,
                key=lambda h: (
                    0 if h.id == top_id else 1,
                    -(critiques_by_id[h.id].overall_score if h.id in critiques_by_id else (h.confidence_score or 0.0)),
                ),
            )[:4]

            hyp_blocks = self._build_hyp_critique_blocks(sorted_hyps, critiques_by_id)
            refined_by_id: Dict[str, RefinedHypothesis] = {}

            try:
                refine_prompt = self.refine_batch_prompt.format(
                    research_question=request.research_question,
                    goals=request.goals or "None specified",
                    constraints=request.constraints or "None specified",
                    supervisor_task=request.supervisor_task or "Refine the strongest hypothesis into an actionable research protocol.",
                    top_id=top_id,
                    hypotheses_with_critiques=hyp_blocks[:self.MAX_CONTEXT_CHARS],
                    literature_synthesis=synthesis_text[:1200],
                )
                raw_refine = local_llm_service.generate_json_response(
                    refine_prompt, enable_thinking=enable_thinking, model=request.model
                )
                refined_by_id, overall_summary = self._extract_refined_batch(
                    raw_refine, sorted_hyps
                )
            except Exception as exc:
                logger.warning(f"Batch hypothesis refinement failed ({exc}); falling back to individual refinement.")

            missing = [h for h in sorted_hyps if h.id not in refined_by_id]
            if missing:
                for r in self._refine_individually(request, missing, critiques_by_id, top_id):
                    refined_by_id[r.hypothesis_id] = r

            refined_hypotheses = [
                refined_by_id[h.id] for h in sorted_hyps if h.id in refined_by_id
            ]

            if refined_hypotheses and not any(r.is_primary_refined for r in refined_hypotheses):
                primary_match = next(
                    (r for r in refined_hypotheses if r.hypothesis_id == top_id),
                    refined_hypotheses[0],
                )
                primary_match.is_primary_refined = True

        primary_refined = next(
            (r for r in refined_hypotheses if r.is_primary_refined),
            refined_hypotheses[0] if refined_hypotheses else None,
        )
        secondary_refined = [r for r in refined_hypotheses if r is not primary_refined]

        primary_block = (
            f"{primary_refined.hypothesis_id} — {primary_refined.refined_title}\n"
            f"Statement: {primary_refined.refined_statement}\n"
            f"Rationale: {primary_refined.refinement_rationale}\n"
            f"Addressed Feedback: {'; '.join(primary_refined.critic_feedback_addressed)}"
            if primary_refined
            else f"Direct Objective: {request.research_question}"
        )
        secondary_block = (
            "\n".join(
                f"- {r.hypothesis_id} ({r.refined_title}): {r.refined_statement}"
                for r in secondary_refined
            )
            if secondary_refined
            else "None"
        )

        # Stage 2: Detailed Research Plan Creation (disabled when ENABLE_RESEARCH_PLAN_GENERATION is False)
        research_plan: Optional[DetailedResearchPlan] = None
        if self.ENABLE_RESEARCH_PLAN_GENERATION:
            plan_prompt = self.plan_prompt.format(
                research_question=request.research_question,
                goals=request.goals or "None specified",
                constraints=request.constraints or "None specified",
                compilation_task=request.compilation_task or "Compile a detailed, structured drug discovery roadmap with methodologies, timelines, and resources.",
                primary_refined_block=primary_block,
                secondary_refined_block=secondary_block,
                literature_brief=self._build_literature_brief(request.literature_summaries, synthesis_text),
            )
            raw_plan = local_llm_service.generate_json_response(
                plan_prompt, enable_thinking=enable_thinking, model=request.model
            )
            research_plan = self._parse_research_plan(raw_plan, request, primary_refined)
        else:
            logger.info("Stage 2 final research plan generation is disabled (ENABLE_RESEARCH_PLAN_GENERATION=False).")

        if not overall_summary:
            if research_plan is not None:
                overall_summary = (
                    f"Refined {len(refined_hypotheses)} hypothesis/hypotheses incorporating Critic & Evidence feedback "
                    f"and compiled a {len(research_plan.methodology_phases)}-phase research plan for '{request.research_question}'."
                )
            else:
                overall_summary = (
                    f"Refined {len(refined_hypotheses)} hypothesis/hypotheses incorporating Critic & Evidence feedback "
                    f"for '{request.research_question}'."
                )

        return PlannerResponse(
            research_question=request.research_question,
            refined_hypotheses=refined_hypotheses,
            research_plan=research_plan,
            overall_summary=overall_summary,
        )


planner_agent = PlannerAgent()

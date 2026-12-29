import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app
from app.agents.planner_agent import planner_agent
from app.schemas.critic import HypothesisCritique
from app.schemas.hypothesis import HypothesisItem
from app.schemas.literature import PaperSummary
from app.schemas.planner import PlannerRequest


SAMPLE_HYPOTHESES = [
    HypothesisItem(
        id="H1",
        title="gem-dF-Cyclopropyl metabolic block on RP-7-001",
        statement="Adding gem-difluorocyclopropyl at C4 lowers HLM CLint < 10 uL/min/mg while keeping IC50 < 2 nM.",
        perspective="Scaffold & Binding Optimization",
        is_primary=True,
        mechanistic_rationale="Blocks CYP benzylic oxidation.",
        evidence_basis=["KRAS_G12D_assay_data.pdf"],
        testable_predictions=["HLM CLint < 10 uL/min/mg"],
        potential_risks=["Steric clash near switch-I"],
        confidence_score=0.85,
    ),
    HypothesisItem(
        id="H2",
        title="RP-7-001 + BI-3406 combination",
        statement="Co-dosing RP-7-001 with BI-3406 delays resistance in PDAC organoids.",
        perspective="Combination Strategy",
        is_primary=False,
        mechanistic_rationale="Blocks SOS1-mediated GTP reload.",
        evidence_basis=["Ryan et al. 2024"],
        testable_predictions=["CI < 0.7 in organoids"],
        potential_risks=["Stromal penetration in PDAC"],
        confidence_score=0.72,
    ),
]

SAMPLE_CRITIQUES = [
    HypothesisCritique(
        hypothesis_id="H1",
        hypothesis_title="gem-dF-Cyclopropyl metabolic block on RP-7-001",
        verdict="Strongly Supported",
        overall_score=0.87,
        scientific_plausibility="Sound metabolic blocking strategy.",
        supporting_evidence=["2.1 nM HTRF IC50"],
        contradicting_evidence=["No co-crystal structure"],
        novelty_check="Novel C4 modification on RP-7 scaffold.",
        assumption_checking=["Switch-I loop accommodates cyclopropyl"],
        testability="Directly testable via FEP+ and HLM.",
        weaknesses=["Steric clash risk"],
        evidence_gaps=["Missing crystal structure"],
        recommended_mitigations=["Run FEP+ against PDB 7RPZ before synthesis"],
    ),
]

SAMPLE_REFINE_OUTPUT = {
    "overall_summary": "H1 was refined with pre-synthesis FEP+ filtering and co-crystallography to mitigate steric clash.",
    "refined_hypotheses": [
        {
            "hypothesis_id": "H1",
            "original_title": "gem-dF-Cyclopropyl metabolic block on RP-7-001",
            "refined_title": "FEP-guided gem-dF-Cyclopropyl RP-7-001 optimization",
            "refined_statement": "Prioritizing FEP+-screened C4 gem-dF-cyclopropyl RP-7-001 analogues with >=2.3 A switch-I clearance will achieve IC50 < 2 nM and HLM CLint < 10 uL/min/mg.",
            "refinement_rationale": "Directly resolves missing crystal data and steric clash risk via structural gating.",
            "critic_feedback_addressed": ["Added pre-synthesis FEP+ steric filter", "Queued co-crystallography"],
            "evidence_integration": ["KRAS_G12D_assay_data.pdf potency baseline"],
            "is_primary_refined": True,
            "updated_confidence": 91,
        },
        {
            "hypothesis_id": "H2",
            "original_title": "RP-7-001 + BI-3406 combination",
            "refined_title": "Stroma-aware RP-7-001 + BI-3406 organoid combination",
            "refined_statement": "Co-dosing optimized RP-7 analogue with BI-3406 in stromal-intact 3D PDAC organoids yields CI < 0.7.",
            "refinement_rationale": "Shifts validation from 2D monolayers to stromal PDAC organoids.",
            "critic_feedback_addressed": ["Addressed 2D vs 3D desmoplasia translation gap"],
            "evidence_integration": ["Ryan et al. 2024"],
            "is_primary_refined": False,
            "updated_confidence": 0.78,
        },
    ],
}

SAMPLE_PLAN_OUTPUT = {
    "plan_title": "KRAS G12D RP-7 Series Lead Optimization Plan",
    "objective": "Optimize RP-7-001 into an orally bioavailable, sub-2 nM KRAS G12D inhibitor obeying Lipinski Ro5.",
    "primary_hypothesis": SAMPLE_REFINE_OUTPUT["refined_hypotheses"][0]["refined_statement"],
    "timeline_summary": "20-week 3-phase translational drug discovery plan",
    "methodology_phases": [
        {
            "phase_id": "P1",
            "phase_name": "Structural Modeling & FEP+ Virtual Screening",
            "timeline": "Weeks 1-6",
            "methods": ["Co-crystallize RP-7-001 with KRAS G12D", "Run FEP+ across C4 gem-dF-cyclopropyl library"],
            "assays_or_tools": ["PDB:7RPZ", "Schrodinger FEP+", "pkCSM"],
            "deliverables": ["Top-10 virtual analogues with >=2.3 A switch-I clearance"],
            "success_criteria": "Predicted ddG < -1.0 kcal/mol and CLint < 15 uL/min/mg",
        },
        {
            "phase_id": "P2",
            "phase_name": "Synthesis & Biochemical Profiling",
            "timeline": "Weeks 7-14",
            "methods": ["4-step Pd-coupled synthesis", "HTRF KRAS G12D vs WT selectivity panel"],
            "assays_or_tools": ["HTRF assay", "NMR/HRMS", "HLM stability assay"],
            "deliverables": ["Lead analogue meeting TPP"],
            "success_criteria": "IC50 < 2 nM, >100-fold WT selectivity, HLM CLint < 10 uL/min/mg",
        },
    ],
    "required_resources": ["Schrodinger Suite", "SYNTHESIS CRO", "HTRF & HLM ADMET core"],
    "expected_results": ["1-2 Ro5-compliant leads with < 2 nM IC50 and >50% CLint reduction"],
    "interpretation_guide": "If P1 FEP+ flags steric clash across all C4 variants, pivot to P2 backup H2 (SOS1 combination).",
    "next_steps": ["Initiate protein expression for crystallography", "Launch 30-compound FEP+ perturbation map"],
    "risk_mitigations": ["If crystallization stalls, proceed using homology model anchored on PDB 7RPZ"],
}


class TestPlannerAgent(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.sample_request = PlannerRequest(
            research_question="Selective oral inhibitors for KRAS G12D in PDAC",
            goals="IC50 < 2 nM and low HLM clearance",
            constraints="Obey Lipinski's Rule of Five",
            supervisor_task="Refine strongest hypothesis into actionable protocol",
            compilation_task="Compile full research roadmap",
            hypotheses=SAMPLE_HYPOTHESES,
            critiques=SAMPLE_CRITIQUES,
            top_recommended_hypothesis_id="H1",
            literature_summaries=[
                PaperSummary(
                    filename="KRAS_G12D_assay_data.pdf",
                    title="KRAS_G12D_assay_data.pdf",
                    source_type="uploaded",
                    source="uploaded",
                    summary="RP-7-001 achieves 2.1 nM IC50.",
                )
            ],
            literature_synthesis="Non-covalent S-IIP binders offer oral potential.",
        )

    @patch("app.agents.planner_agent.local_llm_service.generate_json_response")
    def test_refinement_only_when_plan_generation_disabled(self, mock_llm):
        mock_llm.return_value = SAMPLE_REFINE_OUTPUT

        res = planner_agent.process(self.sample_request)

        self.assertEqual(mock_llm.call_count, 1)
        self.assertEqual(len(res.refined_hypotheses), 2)
        self.assertTrue(res.refined_hypotheses[0].is_primary_refined)
        self.assertEqual(res.refined_hypotheses[0].updated_confidence, 0.91)
        self.assertIsNone(res.research_plan)

    @patch.object(planner_agent, "ENABLE_RESEARCH_PLAN_GENERATION", True)
    @patch("app.agents.planner_agent.local_llm_service.generate_json_response")
    def test_two_stage_refinement_and_plan_creation_when_enabled(self, mock_llm):
        mock_llm.side_effect = [SAMPLE_REFINE_OUTPUT, SAMPLE_PLAN_OUTPUT]

        res = planner_agent.process(self.sample_request)

        self.assertEqual(mock_llm.call_count, 2)
        self.assertEqual(len(res.refined_hypotheses), 2)
        self.assertTrue(res.refined_hypotheses[0].is_primary_refined)
        self.assertEqual(res.refined_hypotheses[0].updated_confidence, 0.91)
        self.assertEqual(res.research_plan.plan_title, "KRAS G12D RP-7 Series Lead Optimization Plan")
        self.assertEqual(len(res.research_plan.methodology_phases), 2)
        self.assertEqual(res.research_plan.methodology_phases[0].phase_id, "P1")

    @patch("app.agents.planner_agent.local_llm_service.generate_json_response")
    def test_refinement_fallback_on_batch_truncation(self, mock_llm):
        mock_llm.side_effect = [
            ValueError("Unterminated string at char 5212"),
            SAMPLE_REFINE_OUTPUT["refined_hypotheses"][0],
            SAMPLE_REFINE_OUTPUT["refined_hypotheses"][1],
        ]

        res = planner_agent.process(self.sample_request)

        self.assertEqual(mock_llm.call_count, 3)
        self.assertEqual(len(res.refined_hypotheses), 2)
        self.assertIsNone(res.research_plan)

    @patch("app.agents.planner_agent.local_llm_service.generate_json_response")
    def test_api_endpoint_refine_and_plan(self, mock_llm):
        mock_llm.return_value = SAMPLE_REFINE_OUTPUT

        response = self.client.post(
            "/api/planner/refine-and-plan",
            json=self.sample_request.model_dump(),
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data["refined_hypotheses"]), 2)
        self.assertIsNone(data["research_plan"])


if __name__ == "__main__":
    unittest.main()

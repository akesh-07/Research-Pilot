import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app
from app.agents.critic_agent import critic_agent
from app.schemas.critic import CriticRequest
from app.schemas.hypothesis import HypothesisItem
from app.schemas.literature import PaperSummary


SAMPLE_HYPOTHESES = [
    HypothesisItem(
        id="H1",
        title="gem-dF-Cyclopropyl metabolic block on RP-7-001",
        statement="Adding gem-difluorocyclopropyl at C4 lowers HLM CLint < 10 uL/min/mg while preserving IC50 < 2 nM.",
        perspective="Scaffold & Binding Optimization",
        is_primary=True,
        mechanistic_rationale="Blocks CYP benzylic oxidation while keeping Asp12 sulfonamide H-bond.",
        evidence_basis=["KRAS_G12D_assay_data.pdf: RP-7-001 IC50 = 2.1 nM"],
        testable_predictions=["HLM CLint drops >= 50%"],
        potential_risks=["Steric clash near switch-I loop"],
        confidence_score=0.85,
    ),
    HypothesisItem(
        id="H2",
        title="KRAS G12D PROTAC degrader",
        statement="Linking RP-7-001 to CRBN achieves >90% KRAS G12D depletion at 50 nM.",
        perspective="Alternative Modality",
        is_primary=False,
        mechanistic_rationale="Induces ubiquitin-proteasome degradation independent of occupancy.",
        evidence_basis=["Zeng et al. 2024"],
        testable_predictions=[">90% degradation in MIA PaCa-2"],
        potential_risks=["Poor oral bioavailability and Ro5 violation (MW > 800 Da)"],
        confidence_score=0.62,
    ),
]

SAMPLE_BATCH_CRITIQUE = {
    "overall_critique_summary": "H1 is strongly supported and Ro5-compliant; H2 faces severe oral permeability barriers.",
    "critiques": [
        {
            "hypothesis_id": "H1",
            "hypothesis_title": "gem-dF-Cyclopropyl metabolic block on RP-7-001",
            "verdict": "Strongly Supported",
            "overall_score": 87,  # Verify 0-100 normalization to 0.87
            "scientific_plausibility": "Biochemically sound metabolic blocking strategy.",
            "plausibility_score": 0.9,
            "supporting_evidence": ["KRAS_G12D_assay_data.pdf confirms 2.1 nM potency"],
            "contradicting_evidence": ["No co-crystal structure exists for RP-7-001 yet"],
            "novelty_check": "Novel application of gem-dF-cyclopropyl to pyrimidine-sulfonamide S-IIP core.",
            "novelty_score": 0.82,
            "assumption_checking": ["Assumes switch-I loop tolerates cyclopropyl steric bulk"],
            "testability": "Directly testable via HLM stability and HTRF IC50 assays.",
            "testability_score": 0.89,
            "weaknesses": ["Moderate steric risk near switch-I"],
            "evidence_gaps": ["Missing RP-7-001 / KRAS G12D X-ray co-crystal"],
            "recommended_mitigations": ["Run FEP+ docking on PDB 7RPZ prior to synthesis"],
        },
        {
            "hypothesis_id": "H2",
            "hypothesis_title": "KRAS G12D PROTAC degrader",
            "verdict": "Speculative / High Risk",
            "overall_score": 0.58,
            "scientific_plausibility": "Mechanistically plausible ternary complex formation.",
            "plausibility_score": 0.7,
            "supporting_evidence": ["Zeng et al. 2024 proof-of-concept for KRAS PROTACs"],
            "contradicting_evidence": ["Violates Lipinski Ro5 oral constraint (MW > 800 Da)"],
            "novelty_check": "High novelty for RP-7 warhead PROTAC.",
            "novelty_score": 0.85,
            "assumption_checking": ["Assumes linker exit vector clears S-IIP pocket"],
            "testability": "Requires Western blot / HiBiT degradation assay.",
            "testability_score": 0.75,
            "weaknesses": ["Hook effect and poor oral bioavailability (F < 5%)"],
            "evidence_gaps": ["No ternary complex modeling available"],
            "recommended_mitigations": ["Defer as backup track unless H1 stalls"],
        },
    ],
}


class TestCriticAgent(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.sample_request = CriticRequest(
            research_question="Selective oral inhibitors for KRAS G12D in PDAC",
            goals="IC50 < 2 nM and oral bioavailability",
            constraints="Obey Lipinski's Rule of Five",
            supervisor_task="Evaluate hypotheses against evidence and ADMET constraints",
            hypotheses=SAMPLE_HYPOTHESES,
            literature_summaries=[
                PaperSummary(
                    filename="KRAS_G12D_assay_data.pdf",
                    title="KRAS_G12D_assay_data.pdf",
                    source_type="uploaded",
                    source="uploaded",
                    summary="RP-7-001 achieves 2.1 nM IC50 with moderate HLM clearance.",
                    important_points=["HLM CLint = 28 uL/min/mg"],
                )
            ],
            literature_synthesis="Non-covalent S-IIP binders show strong oral potential.",
        )

    def test_empty_hypotheses_returns_graceful_response(self):
        req = CriticRequest(research_question="Target KRAS G12D", hypotheses=[])
        res = critic_agent.process(req)
        self.assertEqual(res.critiques, [])
        self.assertEqual(res.ranked_hypothesis_ids, [])
        self.assertIsNone(res.top_recommended_hypothesis_id)
        self.assertIn("No candidate hypotheses", res.overall_critique_summary)

    @patch("app.agents.critic_agent.local_llm_service.generate_json_response")
    def test_batch_critique_ranking_and_normalization(self, mock_llm):
        mock_llm.return_value = SAMPLE_BATCH_CRITIQUE

        res = critic_agent.process(self.sample_request)

        self.assertEqual(mock_llm.call_count, 1)
        self.assertEqual(len(res.critiques), 2)
        self.assertEqual(res.critiques[0].overall_score, 0.87)
        self.assertEqual(res.ranked_hypothesis_ids, ["H1", "H2"])
        self.assertEqual(res.top_recommended_hypothesis_id, "H1")
        self.assertEqual(res.critiques[0].verdict, "Strongly Supported")
        self.assertEqual(res.critiques[1].verdict, "Speculative / High Risk")

    @patch("app.agents.critic_agent.local_llm_service.generate_json_response")
    def test_fallback_to_individual_critiques_on_batch_failure(self, mock_llm):
        mock_llm.side_effect = [
            ValueError("Unterminated string starting at char 5210"),
            {
                "hypothesis_id": "H1",
                "verdict": "Moderately Supported",
                "plausibility_score": 0.7,
                "novelty_score": 0.6,
                "testability_score": 0.8,
                "scientific_plausibility": "Plausible H1.",
                "novelty_check": "Novel H1.",
                "testability": "Testable H1.",
                "supporting_evidence": ["Assay support"],
                "contradicting_evidence": ["No crystal"],
                "assumption_checking": ["Pocket tolerance"],
                "weaknesses": ["Moderate clearance"],
            },
            {
                "hypothesis_id": "H2",
                "verdict": "Strongly Supported",
                "overall_score": 0.91,
                "scientific_plausibility": "Plausible H2.",
                "novelty_check": "Novel H2.",
                "testability": "Testable H2.",
                "weaknesses": ["Ro5 MW"],
            },
        ]

        res = critic_agent.process(self.sample_request)

        self.assertEqual(mock_llm.call_count, 3)
        self.assertEqual(len(res.critiques), 2)
        # H1 overall_score derived as avg(0.7, 0.6, 0.8) = 0.70; H2 = 0.91 -> H2 ranked first
        self.assertEqual(res.critiques[0].overall_score, 0.70)
        self.assertEqual(res.ranked_hypothesis_ids, ["H2", "H1"])
        self.assertEqual(res.top_recommended_hypothesis_id, "H2")

    @patch("app.agents.critic_agent.local_llm_service.generate_json_response")
    def test_compact_summary_format_without_subscores(self, mock_llm):
        mock_llm.return_value = {
            "overall_critique_summary": "H1 is the top lead.",
            "critiques": [
                {
                    "hypothesis_id": "H1",
                    "hypothesis_title": "gem-dF-Cyclopropyl metabolic block on RP-7-001",
                    "verdict": "Strongly Supported",
                    "overall_score": 0.85,
                    "summary": "Biochemically sound, novel C4 modification, and directly testable via HLM stability and HTRF assays.",
                    "supporting_evidence": ["KRAS_G12D_assay_data.pdf confirms 2.1 nM potency"],
                    "contradicting_evidence": ["No co-crystal structure yet"],
                    "assumption_checking": ["Switch-I loop tolerates cyclopropyl bulk"],
                    "weaknesses": ["Moderate steric risk"],
                },
                {
                    "hypothesis_id": "H2",
                    "hypothesis_title": "KRAS G12D PROTAC degrader",
                    "verdict": "Speculative / High Risk",
                    "overall_score": 0.58,
                    "summary": "Mechanistically plausible and novel PROTAC approach, though oral Ro5 compliance and ternary complex assays remain challenging.",
                    "supporting_evidence": ["Zeng et al. 2024 proof-of-concept"],
                    "contradicting_evidence": ["Violates Lipinski Ro5"],
                    "assumption_checking": ["Linker clears S-IIP pocket"],
                    "weaknesses": ["Hook effect and low oral bioavailability"],
                },
            ],
        }

        res = critic_agent.process(self.sample_request)

        self.assertEqual(len(res.critiques), 2)
        self.assertEqual(res.critiques[0].overall_score, 0.85)
        self.assertIn("Biochemically sound", res.critiques[0].summary)
        self.assertIsNone(res.critiques[0].plausibility_score)
        self.assertIsNone(res.critiques[0].novelty_score)
        self.assertIsNone(res.critiques[0].testability_score)

    @patch("app.agents.critic_agent.local_llm_service.generate_json_response")
    def test_api_endpoint_evaluate_hypotheses(self, mock_llm):
        mock_llm.return_value = SAMPLE_BATCH_CRITIQUE

        response = self.client.post(
            "/api/critic/evaluate",
            json=self.sample_request.model_dump(),
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["top_recommended_hypothesis_id"], "H1")
        self.assertEqual(len(data["critiques"]), 2)


if __name__ == "__main__":
    unittest.main()

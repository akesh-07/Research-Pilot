import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app
from app.agents.hypothesis_agent import hypothesis_agent
from app.schemas.hypothesis import HypothesisRequest
from app.schemas.literature import PaperSummary
from app.services.local_llm_service import LocalLLMService


SAMPLE_ANALYSIS_OUTPUT = {
    "overall_reasoning_summary": (
        "Integrating internal RP-7-001 assay SAR with published MRTX1133 structural data and "
        "SOS1/PROTAC literature yields complementary KRAS G12D therapeutic hypotheses."
    ),
    "research_gaps": [
        {
            "gap_id": "G1",
            "title": "Metabolic liability of RP-7-001 benzyl methylene",
            "description": "RP-7-001 shows moderate HLM clearance (28 uL/min/mg) without a co-crystal structure.",
            "supporting_sources": ["KRAS_G12D_assay_data_Q3_2026.pdf"],
        },
        {
            "gap_id": "G2",
            "title": "Adaptive RTK/SOS1 resistance in PDAC",
            "description": "Monotherapy KRAS G12D inhibitors lose durability within 4-8 months.",
            "supporting_sources": ["SOS1 inhibitor BI-3406 and MEK co-inhibition"],
        },
    ],
    "cross_paper_connections": [
        {
            "connection_id": "C1",
            "theme": "Switch-II pocket selectivity combined with SOS1 blockade",
            "papers_involved": [
                "KRAS_G12D_assay_data_Q3_2026.pdf",
                "SOS1 inhibitor BI-3406 and MEK co-inhibition",
            ],
            "insight": "RP-7-001 selectivity over WT-KRAS can be paired with BI-3406 to prevent GTP reload.",
        }
    ],
}

SAMPLE_HYPOTHESES_OUTPUT = {
    "hypotheses": [
        {
            "id": "H1",
            "title": "Metabolic blocking of RP-7-001 C4 position",
            "statement": "Introducing a gem-difluorocyclopropyl group at C4 of RP-7-001 will reduce HLM CLint < 10 uL/min/mg while maintaining IC50 < 2 nM.",
            "perspective": "Scaffold & Binding Optimization",
            "is_primary": True,
            "mechanistic_rationale": "Blocks CYP-mediated benzylic oxidation while preserving the Asp12 sulfonamide H-bond.",
            "evidence_basis": [
                "KRAS_G12D_assay_data_Q3_2026.pdf: RP-7-001 IC50 = 2.1 nM, CLint = 28 uL/min/mg"
            ],
            "addressed_gap": "G1",
            "cross_paper_synthesis": "Combines internal RP-7 SAR with PDB 7RPZ binding geometry.",
            "testable_predictions": [
                "HLM CLint drops by >= 50% compared to RP-7-001",
                "HTRF KRAS G12D IC50 remains <= 2 nM",
            ],
            "potential_risks": ["Potential steric clash near switch-I loop"],
            "confidence_score": 88,  # Intentionally 0-100 to verify normalization to 0.88
        },
        {
            "id": "H2",
            "title": "RP-7-001 + BI-3406 combination synergy",
            "statement": "Co-dosing RP-7-001 analogue with SOS1 inhibitor BI-3406 will yield CI < 0.7 in PDAC organoids.",
            "perspective": "Combination Strategy",
            "is_primary": False,
            "mechanistic_rationale": "Blocks nucleotide exchange-driven reactivation of KRAS G12D.",
            "evidence_basis": ["SOS1 inhibitor BI-3406 and MEK co-inhibition"],
            "addressed_gap": "G2",
            "testable_predictions": ["Delayed resistance > 12 weeks in 3D PDAC organoids"],
            "potential_risks": ["Reduced stromal penetration in desmoplastic PDAC"],
            "confidence_score": 0.76,
        },
    ]
}


class TestHypothesisAgent(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.sample_request = HypothesisRequest(
            research_question="Selective small-molecule inhibitors for KRAS G12D in PDAC",
            goals="Achieve IC50 < 2 nM and low HLM clearance",
            constraints="Obey Lipinski's Rule of Five",
            supervisor_task="Formulate testable KRAS G12D drug discovery hypotheses",
            literature_summaries=[
                PaperSummary(
                    filename="KRAS_G12D_assay_data_Q3_2026.pdf",
                    title="KRAS_G12D_assay_data_Q3_2026.pdf",
                    source_type="uploaded",
                    source="uploaded",
                    summary="RP-7-001 achieves 2.1 nM HTRF IC50 and 94-fold selectivity over WT-KRAS.",
                    important_points=["RP-7-001 HLM CLint is 28 uL/min/mg"],
                ),
                PaperSummary(
                    filename="SOS1_BI3406.pdf",
                    title="SOS1 inhibitor BI-3406 and MEK co-inhibition",
                    source_type="web_discovered",
                    source="pubmed",
                    year=2024,
                    summary="SOS1 inhibition delays adaptive MAPK reactivation in KRAS-driven tumors.",
                    important_points=["Synergy observed with KRAS inhibitors"],
                ),
            ],
            literature_synthesis="S-IIP binders show strong potency but require resistance mitigation.",
            num_hypotheses=2,
        )

    def test_clean_json_content_strips_think_and_fences(self):
        raw = '<think>reasoning here</think>\n```json\n{"ok": true}\n```'
        cleaned = LocalLLMService._clean_json_content(raw)
        self.assertEqual(cleaned, '{"ok": true}')

    @patch("app.agents.hypothesis_agent.local_llm_service.generate_json_response")
    def test_agent_two_stage_process_and_normalization(self, mock_llm):
        mock_llm.side_effect = [SAMPLE_ANALYSIS_OUTPUT, SAMPLE_HYPOTHESES_OUTPUT]

        result = hypothesis_agent.process(self.sample_request)

        self.assertEqual(mock_llm.call_count, 2)
        self.assertEqual(result.research_question, self.sample_request.research_question)
        self.assertEqual(len(result.research_gaps), 2)
        self.assertEqual(len(result.cross_paper_connections), 1)
        self.assertEqual(len(result.hypotheses), 2)
        self.assertTrue(result.hypotheses[0].is_primary)
        self.assertEqual(result.hypotheses[0].confidence_score, 0.88)
        self.assertEqual(result.hypotheses[1].confidence_score, 0.76)

        # Verify stage 1 prompt includes both paper titles and synthesis
        analysis_prompt = mock_llm.call_args_list[0][0][0]
        self.assertIn("KRAS_G12D_assay_data_Q3_2026.pdf", analysis_prompt)
        self.assertIn("SOS1 inhibitor BI-3406 and MEK co-inhibition", analysis_prompt)
        self.assertIn("S-IIP binders show strong potency", analysis_prompt)

    @patch("app.agents.hypothesis_agent.local_llm_service.generate_json_response")
    def test_agent_fallback_to_individual_hypotheses_on_batch_truncation(self, mock_llm):
        # Stage 1 succeeds, Stage 2 batch fails (e.g., Untermiated string), then individual calls succeed
        mock_llm.side_effect = [
            SAMPLE_ANALYSIS_OUTPUT,
            ValueError("Unterminated string starting at: line 64 column 32 (char 5217)"),
            {
                "id": "H1",
                "title": "Fallback Hypothesis 1",
                "statement": "Test hypothesis A.",
                "perspective": "Scaffold & Binding Optimization",
                "is_primary": False,
                "mechanistic_rationale": "Rationale A",
                "confidence_score": 0.4,
            },
            {
                "id": "H2",
                "title": "Fallback Hypothesis 2",
                "statement": "Test hypothesis B.",
                "perspective": "Combination Strategy & Pathway Synergy",
                "is_primary": False,
                "mechanistic_rationale": "Rationale B",
                "confidence_score": 0.9,
            },
        ]

        empty_lit_request = HypothesisRequest(
            research_question="Target BACE1 in Alzheimer's disease",
            num_hypotheses=2,
        )
        result = hypothesis_agent.process(empty_lit_request)

        self.assertEqual(len(result.hypotheses), 2)
        self.assertFalse(result.hypotheses[0].is_primary)
        self.assertTrue(result.hypotheses[1].is_primary)
        self.assertTrue(bool(result.overall_reasoning_summary))

    @patch("app.agents.hypothesis_agent.local_llm_service.generate_json_response")
    def test_api_endpoint_generate_hypotheses(self, mock_llm):
        mock_llm.side_effect = [SAMPLE_ANALYSIS_OUTPUT, SAMPLE_HYPOTHESES_OUTPUT]

        response = self.client.post(
            "/api/hypothesis/generate",
            json=self.sample_request.model_dump(),
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data["hypotheses"]), 2)
        self.assertEqual(data["hypotheses"][0]["id"], "H1")
        self.assertEqual(data["research_gaps"][0]["gap_id"], "G1")

    @patch("app.agents.hypothesis_agent.local_llm_service.generate_json_response")
    def test_fast_mode_disables_thinking(self, mock_llm):
        mock_llm.side_effect = [SAMPLE_ANALYSIS_OUTPUT, SAMPLE_HYPOTHESES_OUTPUT]
        fast_req = self.sample_request.model_copy(update={"fast_mode": True})

        hypothesis_agent.process(fast_req)

        for call in mock_llm.call_args_list:
            self.assertEqual(call.kwargs.get("enable_thinking"), False)


if __name__ == "__main__":
    unittest.main()

import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app
from app.agents.supervisor_agent import supervisor_agent
from app.schemas.research import SupervisorRequest


class TestSupervisorAgent(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.relevant_request = SupervisorRequest(
            research_question="Discovery of selective small-molecule allosteric inhibitors for KRAS G12D in pancreatic cancer",
            goals="Identify novel bioactive chemical scaffolds with high binding affinity (Kd < 50 nM) and favorable ADMET characteristics",
            constraints="Focus on molecules obeying Lipinski's Rule of Five, minimizing wild-type KRAS toxicity",
            uploaded_files=[],
        )
        self.off_domain_request = SupervisorRequest(
            research_question="Build an e-commerce shopping cart website using React and Stripe",
            goals="Support user login and checkout",
            constraints="Use Tailwind CSS",
            uploaded_files=[],
        )

    @patch("app.agents.supervisor_agent.local_llm_service.generate_json_response")
    def test_off_domain_query_rejected_before_generating_tasks(self, mock_llm):
        mock_llm.return_value = {
            "is_relevant": False,
            "reason": "The request is about e-commerce web development, not drug discovery.",
        }

        res = supervisor_agent.process(self.off_domain_request)

        # Should stop after the domain relevance check without calling task generation
        self.assertEqual(mock_llm.call_count, 1)
        self.assertFalse(res.is_relevant)
        self.assertEqual(res.agent_tasks, [])
        self.assertIn("e-commerce", res.rejection_reason)

    @patch("app.agents.supervisor_agent.local_llm_service.generate_json_response")
    def test_relevant_query_generates_tasks(self, mock_llm):
        mock_llm.side_effect = [
            {
                "is_relevant": True,
                "reason": "Targets KRAS G12D allosteric small-molecule drug discovery.",
            },
            {
                "workflow_name": "Drug Discovery Pipeline: KRAS G12D",
                "agent_tasks": [
                    {"agent": "Literature Search Agent", "task": "Search KRAS G12D literature."},
                    {"agent": "Hypothesis Generator Agent", "task": "Generate KRAS G12D hypotheses."},
                    {"agent": "Critic & Evidence Agent", "task": "Critique KRAS G12D hypotheses."},
                    {"agent": "Refinement & Research Planner Agent", "task": "Refine top KRAS G12D lead."},
                    {"agent": "Research Plan Compilation", "task": "Compile KRAS G12D roadmap."},
                ],
            },
        ]

        res = supervisor_agent.process(self.relevant_request)

        self.assertEqual(mock_llm.call_count, 2)
        self.assertTrue(res.is_relevant)
        self.assertEqual(len(res.agent_tasks), 5)
        self.assertEqual(res.workflow_name, "Drug Discovery Pipeline: KRAS G12D")

    @patch("app.agents.supervisor_agent.local_llm_service.generate_json_response")
    def test_api_endpoint_returns_rejection_for_off_domain_query(self, mock_llm):
        mock_llm.return_value = {
            "is_relevant": False,
            "reason": "Stock market forecasting is unrelated to pharmaceutical drug discovery.",
        }

        response = self.client.post(
            "/api/supervisor/tasks",
            json={
                "research_question": "Predict stock market prices using LSTM",
                "uploaded_files": [],
            },
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertFalse(data["is_relevant"])
        self.assertEqual(data["agent_tasks"], [])
        self.assertIn("Stock market", data["rejection_reason"])


if __name__ == "__main__":
    unittest.main()

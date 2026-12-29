import unittest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from app.main import app
from app.services.local_llm_service import LocalLLMService


MOCK_LM_STUDIO_MODELS = [
    {
        "type": "llm",
        "key": "google_txgemma-9b-chat",
        "display_name": "Google Txgemma 9B Chat",
        "architecture": "gemma2",
        "params_string": "9B",
        "quantization": {"name": "Q3_K_S"},
        "size_bytes": 4337665504,
        "max_context_length": 8192,
        "loaded_instances": [{"id": "google_txgemma-9b-chat"}],
        "capabilities": {},
    },
    {
        "type": "llm",
        "key": "qwen_qwen3-8b",
        "display_name": "Qwen Qwen3 8B",
        "architecture": "qwen3",
        "params_string": "8B",
        "quantization": {"name": "Q4_K_M"},
        "size_bytes": 5027784224,
        "max_context_length": 32768,
        "loaded_instances": [],
        "capabilities": {"reasoning": {"allowed_options": ["off", "on"], "default": "on"}},
    },
    {
        "type": "embedding",
        "key": "text-embedding-nomic-embed-text-v1.5",
        "display_name": "Nomic Embed",
        "loaded_instances": [],
    },
]


class TestModelSwitching(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    @patch("app.services.local_llm_service.LocalLLMService._fetch_lm_studio_models_raw")
    def test_get_models_filters_llms_and_marks_loaded(self, mock_raw):
        mock_raw.return_value = MOCK_LM_STUDIO_MODELS
        res = self.client.get("/api/models")

        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["lm_studio_reachable"])
        self.assertEqual(data["active_model"], "google_txgemma-9b-chat")
        self.assertEqual(len(data["models"]), 2)
        self.assertTrue(data["models"][0]["is_loaded"])
        self.assertFalse(data["models"][0]["supports_thinking"])
        self.assertFalse(data["models"][1]["is_loaded"])
        self.assertTrue(data["models"][1]["supports_thinking"])

    @patch("app.services.local_llm_service.subprocess.run")
    @patch("app.services.local_llm_service.LocalLLMService._fetch_lm_studio_models_raw")
    def test_ensure_model_loaded_skips_when_already_loaded(self, mock_raw, mock_subproc):
        mock_raw.return_value = MOCK_LM_STUDIO_MODELS
        svc = LocalLLMService()

        result = svc.ensure_model_loaded("google_txgemma-9b-chat")

        self.assertEqual(result["status"], "already_loaded")
        mock_subproc.assert_not_called()

    @patch("app.services.local_llm_service.subprocess.run")
    @patch("app.services.local_llm_service.LocalLLMService._fetch_lm_studio_models_raw")
    def test_ensure_model_loaded_unloads_before_loading_new_model(self, mock_raw, mock_subproc):
        mock_raw.return_value = MOCK_LM_STUDIO_MODELS
        mock_subproc.return_value = MagicMock(returncode=0, stdout="", stderr="")
        svc = LocalLLMService()

        result = svc.ensure_model_loaded("qwen_qwen3-8b")

        self.assertEqual(result["status"], "switched")
        self.assertEqual(result["unloaded"], ["google_txgemma-9b-chat"])
        self.assertEqual(mock_subproc.call_count, 2)
        self.assertEqual(mock_subproc.call_args_list[0][0][0], ["lms", "unload", "--all"])
        self.assertEqual(
            mock_subproc.call_args_list[1][0][0],
            ["lms", "load", "qwen_qwen3-8b", "-y", "--identifier", "qwen_qwen3-8b"],
        )

    @patch("app.services.local_llm_service.LocalLLMService._fetch_lm_studio_models_raw")
    def test_no_think_only_appended_for_thinking_models(self, mock_raw):
        mock_raw.return_value = MOCK_LM_STUDIO_MODELS
        svc = LocalLLMService()
        svc.ensure_model_loaded = MagicMock(return_value={"status": "already_loaded"})
        svc.client = MagicMock()
        svc.client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(content='{"ok": true}'))]
        )

        # Direct model (TxGemma) should NOT receive /no_think
        svc.generate_json_response("Hello prompt", enable_thinking=False, model="google_txgemma-9b-chat")
        sent_msg = svc.client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
        self.assertEqual(sent_msg, "Hello prompt")

        # Thinking model (Qwen3) SHOULD receive /no_think when enable_thinking=False
        svc.generate_json_response("Hello prompt", enable_thinking=False, model="qwen_qwen3-8b")
        sent_msg_qwen = svc.client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
        self.assertTrue(sent_msg_qwen.endswith("/no_think"))


if __name__ == "__main__":
    unittest.main()

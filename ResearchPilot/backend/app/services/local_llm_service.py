import json
import re
import subprocess
import threading
from typing import Any, Dict, List, Optional

import requests
from openai import OpenAI

from app.core.logging import logger


class LocalLLMService:
    LM_STUDIO_ORIGIN = "http://localhost:1234"
    DEFAULT_MODEL = "qwen_qwen3-8b"

    def __init__(self):
        """Initialize the OpenAI-compatible LM Studio client and model-switch lock."""
        # LM Studio exposes an OpenAI-compatible API on port 1234 by default.
        logger.info("Connecting to LM Studio Local Server...")
        self.client = OpenAI(base_url=f"{self.LM_STUDIO_ORIGIN}/v1", api_key="lm-studio")
        self._switch_lock = threading.Lock()

    @staticmethod
    def _clean_json_content(content: str) -> str:
        """Strip Qwen <think> blocks, markdown fences, and surrounding non-JSON text."""
        content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()

        if content.startswith("```json"):
            content = content[7:]
        elif content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]
        content = content.strip()

        # If extra prose surrounds the JSON, extract the outermost object or array
        if not (content.startswith("{") or content.startswith("[")):
            obj_start = content.find("{")
            arr_start = content.find("[")
            starts = [i for i in (obj_start, arr_start) if i != -1]
            if starts:
                start = min(starts)
                end_char = "}" if content[start] == "{" else "]"
                end = content.rfind(end_char)
                if end > start:
                    content = content[start : end + 1]
        return content.strip()

    def _fetch_lm_studio_models_raw(self) -> List[Dict[str, Any]]:
        """Fetch raw model descriptors from LM Studio's local REST API."""
        res = requests.get(f"{self.LM_STUDIO_ORIGIN}/api/v1/models", timeout=3)
        res.raise_for_status()
        data = res.json()
        return data.get("models", [])

    def list_available_models(self) -> Dict[str, Any]:
        """List installed LLM models from LM Studio along with loaded state and capabilities."""
        try:
            raw_models = self._fetch_lm_studio_models_raw()
            models: List[Dict[str, Any]] = []
            active_model: Optional[str] = None

            for m in raw_models:
                if m.get("type") != "llm":
                    continue
                key = m.get("key")
                loaded_instances = m.get("loaded_instances") or []
                is_loaded = len(loaded_instances) > 0
                if is_loaded and active_model is None:
                    active_model = key

                quant = m.get("quantization") or {}
                caps = m.get("capabilities") or {}
                supports_thinking = bool(caps.get("reasoning")) or ("qwen3" in (key or "").lower())
                size_bytes = m.get("size_bytes") or 0

                models.append({
                    "key": key,
                    "display_name": m.get("display_name") or key,
                    "architecture": m.get("architecture") or "",
                    "params_string": m.get("params_string") or "",
                    "quantization": quant.get("name") or "",
                    "size_gb": round(size_bytes / (1024 ** 3), 2) if size_bytes else None,
                    "max_context_length": m.get("max_context_length"),
                    "is_loaded": is_loaded,
                    "supports_thinking": supports_thinking,
                })

            return {
                "lm_studio_reachable": True,
                "active_model": active_model,
                "models": models,
            }
        except Exception as e:
            logger.warning(f"Could not query LM Studio models endpoint: {e}")
            return {
                "lm_studio_reachable": False,
                "active_model": None,
                "models": [
                    {
                        "key": "google_txgemma-9b-chat",
                        "display_name": "Google Txgemma 9B Chat",
                        "architecture": "gemma2",
                        "params_string": "9B",
                        "quantization": "Q3_K_S",
                        "size_gb": 4.04,
                        "max_context_length": 8192,
                        "is_loaded": False,
                        "supports_thinking": False,
                    },
                    {
                        "key": "qwen_qwen3-8b",
                        "display_name": "Qwen Qwen3 8B",
                        "architecture": "qwen3",
                        "params_string": "8B",
                        "quantization": "Q4_K_M",
                        "size_gb": 4.68,
                        "max_context_length": 32768,
                        "is_loaded": False,
                        "supports_thinking": True,
                    },
                ],
            }

    def _supports_thinking(self, model_key: str) -> bool:
        """Return whether the target model supports reasoning/thinking tokens."""
        info = self.list_available_models()
        for m in info.get("models", []):
            if m.get("key") == model_key:
                return bool(m.get("supports_thinking"))
        return "qwen3" in model_key.lower()

    def ensure_model_loaded(self, target_model: str) -> Dict[str, Any]:
        """
        Ensure target_model is loaded in LM Studio. If a different model is currently
        loaded in VRAM, automatically eject it first to fit within 6 GB VRAM.
        """
        with self._switch_lock:
            try:
                raw_models = self._fetch_lm_studio_models_raw()
            except Exception as e:
                logger.warning(f"Skipping auto-switch check (LM Studio /api/v1/models unreachable): {e}")
                return {"status": "skipped", "model": target_model}

            loaded_keys: List[str] = []
            target_already_loaded = False
            for m in raw_models:
                if m.get("type") != "llm":
                    continue
                instances = m.get("loaded_instances") or []
                if instances:
                    loaded_keys.append(m.get("key"))
                    instance_ids = [inst.get("id") for inst in instances]
                    if m.get("key") == target_model or target_model in instance_ids:
                        target_already_loaded = True

            if target_already_loaded and len(loaded_keys) == 1:
                return {"status": "already_loaded", "model": target_model, "unloaded": []}

            unloaded: List[str] = []
            if loaded_keys:
                logger.info(f"Ejecting currently loaded LM Studio model(s) {loaded_keys} before loading '{target_model}'...")
                unload_res = subprocess.run(
                    ["lms", "unload", "--all"],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if unload_res.returncode != 0:
                    raise RuntimeError(
                        f"Failed to unload previous LM Studio model(s): {unload_res.stderr or unload_res.stdout}"
                    )
                unloaded = loaded_keys

            if not target_already_loaded or unloaded:
                logger.info(f"Loading LM Studio model '{target_model}'...")
                load_res = subprocess.run(
                    ["lms", "load", target_model, "-y", "--identifier", target_model],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                if load_res.returncode != 0:
                    raise RuntimeError(
                        f"Failed to load LM Studio model '{target_model}': {load_res.stderr or load_res.stdout}"
                    )

            return {"status": "switched", "model": target_model, "unloaded": unloaded}

    def generate_json_response(
        self,
        prompt: str,
        enable_thinking: bool = True,
        model: Optional[str] = None,
    ) -> dict:
        """Ensure target model is loaded in LM Studio, run chat completion, and parse JSON."""
        content = ""
        target_model = (model or self.DEFAULT_MODEL).strip()
        try:
            self.ensure_model_loaded(target_model)
            supports_thinking = self._supports_thinking(target_model)
            # Appending /no_think disables hidden reasoning tokens on Qwen3 models in fast mode
            use_no_think = supports_thinking and not enable_thinking

            logger.info(
                f"Asking LM Studio (model={target_model}, thinking={'off' if use_no_think else ('on' if supports_thinking else 'n/a')})..."
            )
            effective_prompt = f"{prompt}\n/no_think" if use_no_think else prompt

            response = self.client.chat.completions.create(
                model=target_model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are ResearchPilot AI, an expert research intelligence system strictly and exclusively "
                            "specialized in biomedical, biochemical, and pharmaceutical drug discovery research. "
                            "CRITICAL ADHERENCE CONSTRAINT: You must ALWAYS stay strictly within the exact scope of the "
                            "user's research prompt. All generated tasks, paper summaries, extracted points, and syntheses "
                            "must be directly and specifically relevant ONLY to what research the user requested. "
                            "Never deviate into unrelated diseases, unrequested targets, or generic scientific trivia. "
                            "You MUST output ONLY valid JSON. No markdown formatting, no explanations, no text before or after the JSON."
                        ),
                    },
                    {"role": "user", "content": effective_prompt},
                ],
                temperature=0.6,
            )

            raw_content = (response.choices[0].message.content or "").strip()
            content = self._clean_json_content(raw_content)
            return json.loads(content)

        except Exception as e:
            logger.error(f"Error calling LM Studio (model={target_model}, response_len={len(content)}): {e}")
            raise e


local_llm_service = LocalLLMService()

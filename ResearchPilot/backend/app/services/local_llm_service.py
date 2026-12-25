from openai import OpenAI
import json
import re
from app.core.logging import logger

class LocalLLMService:
    def __init__(self):
        # LM Studio exposes an OpenAI-compatible API on port 1234 by default.
        logger.info("Connecting to LM Studio Local Server...")
        self.client = OpenAI(base_url="http://localhost:1234/v1", api_key="lm-studio")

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

    def generate_json_response(self, prompt: str, enable_thinking: bool = True) -> dict:
        content = ""
        try:
            logger.info(f"Asking LM Studio (thinking={'on' if enable_thinking else 'off'})...")
            effective_prompt = prompt if enable_thinking else f"{prompt}\n/no_think"
            
            response = self.client.chat.completions.create(
                model="qwen_qwen3-8b", # The exact identifier from LM Studio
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
                        )
                    },
                    {"role": "user", "content": effective_prompt}
                ],
                temperature=0.6
            )
            
            raw_content = (response.choices[0].message.content or "").strip()
            content = self._clean_json_content(raw_content)
            return json.loads(content)
            
        except Exception as e:
            logger.error(f"Error calling LM Studio (response_len={len(content)}): {e}")
            raise e

local_llm_service = LocalLLMService()

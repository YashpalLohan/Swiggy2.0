import httpx

from ..config import settings
from ..models import Intent
from .intents import fallback_parse, parse_intent_async


class IntentLLMProvider:
    """Provider boundary for structured JSON chat-completion compatible LLM APIs."""
    async def generate(self, text: str, *, attempt: int) -> str:
        raise NotImplementedError


class OpenAICompatibleIntentProvider(IntentLLMProvider):
    def __init__(self, provider: str, api_key: str, base_url: str, model: str):
        self.provider=provider
        self.api_key=api_key
        self.base_url=base_url.rstrip("/")
        self.model=model

    async def generate(self, text: str, *, attempt: int) -> str:
        schema=Intent.model_json_schema()
        prompt="Parse the student's food intent. Return only an object that matches the supplied JSON schema."
        if attempt:
            prompt+=" Your previous response failed validation; correct it and return schema-valid JSON only."
        async with httpx.AsyncClient(timeout=25) as client:
            response=await client.post(f"{self.base_url}/chat/completions",
                headers={"Authorization":f"Bearer {self.api_key}","Content-Type":"application/json"},
                json={"model":self.model,"messages":[{"role":"system","content":prompt},{"role":"user","content":text}],
                      "response_format":{"type":"json_schema","json_schema":{"name":"food_intent","strict":True,"schema":schema}}})
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]


async def parse_from_environment(text: str, diet: str = "veg") -> Intent:
    if not settings.llm_provider or not settings.llm_api_key:
        return fallback_parse(text,diet)
    base_url=settings.llm_base_url or ("https://api.openai.com/v1" if settings.llm_provider.lower()=="openai" else "")
    if not base_url:
        return fallback_parse(text,diet)
    provider=OpenAICompatibleIntentProvider(settings.llm_provider,settings.llm_api_key,base_url,settings.llm_model)
    return await parse_intent_async(text,diet,provider.generate)

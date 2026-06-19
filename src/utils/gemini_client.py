"""LLM client using Featherless.ai (OpenAI-compatible API)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import FEATHERLESS_API_KEY, FEATHERLESS_MODEL, FEATHERLESS_BASE_URL


def call_gemini(prompt: str, max_tokens: int = 1024) -> str:
    """Call Featherless.ai and return the text response."""
    from openai import OpenAI
    client = OpenAI(api_key=FEATHERLESS_API_KEY, base_url=FEATHERLESS_BASE_URL)
    response = client.chat.completions.create(
        model=FEATHERLESS_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tokens,
        temperature=0.1,
    )
    return response.choices[0].message.content.strip()


def api_key_available() -> bool:
    return bool(FEATHERLESS_API_KEY)

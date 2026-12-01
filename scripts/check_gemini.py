"""Checks that GEMINI_API_KEY and LLM_MODEL in .env work, with one tiny request. Usage: make check-gemini"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app.config import settings  # noqa: E402

if not settings.GEMINI_API_KEY:
    sys.exit("✗ GEMINI_API_KEY is empty in .env (get one at https://aistudio.google.com/apikey)")

from google import genai  # noqa: E402
from google.genai import types  # noqa: E402

client = genai.Client(api_key=settings.GEMINI_API_KEY, http_options=types.HttpOptions(timeout=30000))
print(f"Testing model '{settings.LLM_MODEL}' ...")
try:
    r = client.models.generate_content(
        model=settings.LLM_MODEL,
        contents='Reply with JSON {"ok": true}',
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    print(f"✓ Gemini works. Reply: {r.text.strip()[:100]}")
    if settings.LLM_PROVIDER.lower() != "gemini":
        print("! Note: LLM_PROVIDER is not 'gemini' in .env, so the agent won't use it yet.")
except Exception as e:
    print(f"✗ Gemini call failed: {e}")
    try:
        names = [m.name.replace("models/", "") for m in client.models.list() if "flash" in m.name]
        if names:
            print("Models your key can use (set one as LLM_MODEL in .env):")
            for n in sorted(names)[-10:]:
                print(f"   {n}")
    except Exception:
        pass
    sys.exit(1)

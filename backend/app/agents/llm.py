"""
LLM access for the agent.

PartsPilot uses Google Gemini when LLM_PROVIDER=gemini and GEMINI_API_KEY is set.
Without a key (or with LLM_PROVIDER=mock) the agent still runs end to end using
deterministic heuristics, and every result says which mode produced it.

Every LLM call is optional: if a call fails, times out or returns invalid JSON,
callers fall back to heuristics instead of crashing the review.
"""

import json
import logging
import re
import threading
import time
from typing import Any, Optional

from app.config import settings

logger = logging.getLogger("partspilot.llm")


class LLMClient:
    """Thin wrapper that returns parsed JSON or None. Enforces a per-review call budget."""

    def __init__(self, max_calls: Optional[int] = None):
        self.max_calls = max_calls if max_calls is not None else settings.LLM_MAX_CALLS_PER_REVIEW
        self.calls = 0
        self.failures = 0
        self.successes = 0
        self.last_error: Optional[str] = None
        self._lock = threading.Lock()
        self._client = None
        self.model = settings.LLM_MODEL
        if settings.llm_enabled:
            try:
                from google import genai
                from google.genai import types

                self._types = types
                self._client = genai.Client(
                    api_key=settings.GEMINI_API_KEY,
                    http_options=types.HttpOptions(timeout=settings.LLM_TIMEOUT_SECONDS * 1000),
                )
            except Exception as e:  # pragma: no cover - depends on environment
                logger.warning("Could not initialise Gemini client: %s", e)
                self.last_error = str(e)
                self._client = None

    @property
    def available(self) -> bool:
        return self._client is not None and self.calls < self.max_calls

    @property
    def mode(self) -> str:
        if self._client is None:
            return "heuristic (no LLM key)"
        if self.failures and self.successes == 0:
            return f"heuristic (Gemini unavailable: {(self.last_error or 'error')[:120]})"
        if self.failures:
            return f"gemini ({self.model}), {self.failures} call(s) fell back to heuristics"
        return f"gemini ({self.model})"

    def generate_json(self, system: str, prompt: str) -> Optional[Any]:
        """Asks the model for JSON. Returns the parsed object or None on any problem."""
        with self._lock:
            if not self.available:
                return None
            self.calls += 1
        try:
            text = self._generate_with_retry(system, prompt)
            self.successes += 1
            return parse_json_loose(text)
        except Exception as e:
            self.failures += 1
            self.last_error = str(e)[:300]
            logger.warning("Gemini call failed: %s", self.last_error)
            # Stop calling a model that is clearly misconfigured (bad key / unknown model)
            low = self.last_error.lower()
            if any(k in low for k in ("api key", "permission", "not found", "404", "401", "403")):
                with self._lock:
                    self.calls = self.max_calls
            return None

    def _call(self, model: str, system: str, prompt: str) -> str:
        response = self._client.models.generate_content(
            model=model,
            contents=prompt,
            config=self._types.GenerateContentConfig(system_instruction=system, response_mime_type="application/json"),
        )
        return (response.text or "").strip()

    def _generate_with_retry(self, system: str, prompt: str) -> str:
        """Busy model (503/429): wait and retry once, then switch to LLM_FALLBACK_MODEL for the rest of the review."""
        try:
            return self._call(self.model, system, prompt)
        except Exception as e:
            if not _is_busy(e):
                raise
            logger.info("Model %s is busy, retrying in 3 s", self.model)
            time.sleep(3)
            try:
                return self._call(self.model, system, prompt)
            except Exception as e2:
                fallback = settings.LLM_FALLBACK_MODEL
                if not _is_busy(e2) or not fallback or fallback == self.model:
                    raise
                logger.warning("Model %s still busy; switching to %s", self.model, fallback)
                text = self._call(fallback, system, prompt)
                self.model = fallback
                return text


def _is_busy(e: Exception) -> bool:
    msg = str(e).upper()
    return any(k in msg for k in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "OVERLOADED", "HIGH DEMAND"))


def parse_json_loose(text: str) -> Optional[Any]:
    """Parses JSON, tolerating ```json fences or leading prose."""
    if not text:
        return None
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"(\{.*\}|\[.*\])", text, re.S)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                return None
    return None

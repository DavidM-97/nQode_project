"""The only place that talks to Gemini: request spacing, retries and the request cap."""

import time

from langchain_core.exceptions import ModelAPIError, ModelRateLimitError
from langchain_google_genai import ChatGoogleGenerativeAI

from . import config

# 429 is a ModelRateLimitError. 5xx, timeouts and connection problems are ModelAPIErrors.
TEMPORARY_ERRORS = (ModelRateLimitError, ModelAPIError)


class ModelClient:
    """Wraps a chat model so that every request respects the rate limits."""

    def __init__(self, model, max_retries: int = config.MAX_RETRIES):
        self.model = model
        self.max_retries = max_retries
        self.requests = 0
        self._last_request = float("-inf")

    def ask(self, messages: list):
        """Send the conversation and return the model's reply. Temporary errors are retried."""
        attempt = 0
        while True:
            self._wait_for_turn()
            try:
                return self.model.invoke(messages)
            except TEMPORARY_ERRORS as error:
                if attempt >= self.max_retries or is_daily_limit(error):
                    raise
                wait = min(60, 5 * 2**attempt)
                attempt += 1
                print(f"    {type(error).__name__}, retry {attempt}/{self.max_retries} in {wait}s", flush=True)
                time.sleep(wait)

    def _wait_for_turn(self) -> None:
        if self.requests >= config.MAX_REQUESTS_PER_RUN:
            raise RuntimeError(f"request cap of {config.MAX_REQUESTS_PER_RUN} per run reached")
        time.sleep(max(0, self._last_request + config.SECONDS_BETWEEN_REQUESTS - time.monotonic()))
        self._last_request = time.monotonic()
        self.requests += 1


def is_daily_limit(error: Exception) -> bool:
    """Waiting a minute doesn't help once the daily quota is used up."""
    return "PerDay" in str(error)


def gemini(tools: list):
    return ChatGoogleGenerativeAI(
        model=config.MODEL,
        google_api_key=config.load_api_key(),
        temperature=0,
        timeout=config.REQUEST_TIMEOUT_SECONDS,
        max_retries=0,  # ModelClient does the retrying, so that every request is counted
    ).bind_tools(tools)

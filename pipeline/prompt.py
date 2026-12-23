"""Builds what the model is told at the start of each claim."""

import hashlib
import json

from langchain_core.messages import HumanMessage, SystemMessage

from . import config
from .facts import Facts

SYSTEM_PROMPT = """\
You read one employee expense claim for Example Ltd and report the facts about it.

{policy}

# Process

1. You MUST call get_claim with the claim id.
2. You MUST call read_pdf with the document file name from get_claim.
3. You MUST then call submit_facts exactly once.

You MUST NOT invent or convert amounts, and MUST NOT assume facts that are not in the claim or the document.
"""

CLAIM_PROMPT = "Claim id: {claim_id}. Process it now."


def system_prompt() -> str:
    return SYSTEM_PROMPT.format(policy=config.POLICY_FILE.read_text(encoding="utf-8").strip())


def build_messages(claim_id: int) -> list:
    return [
        SystemMessage(content=system_prompt()),
        HumanMessage(content=CLAIM_PROMPT.format(claim_id=claim_id)),
    ]


def prompt_hash() -> str:
    """Changes when the model, prompt, policy or requested facts change, which makes the cache invalid."""
    everything = config.MODEL + system_prompt() + CLAIM_PROMPT + json.dumps(Facts.model_json_schema())
    return hashlib.sha256(everything.encode("utf-8")).hexdigest()

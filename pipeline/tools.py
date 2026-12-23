"""The three tools the model can call."""

import json
from dataclasses import asdict
from pathlib import Path

from langchain_core.tools import tool

from .facts import Facts
from .inputs import Inputs


@tool(args_schema=Facts)
def submit_facts(**facts) -> str:
    """Report the facts about the claim. Call this exactly once, after reading the document."""
    return "recorded"  # never runs: graph.py picks the facts out of the tool call


def make_lookup_tools(inputs: Inputs) -> list:
    """The tools that give the model information about a claim."""

    @tool
    def get_claim(claim_id: int) -> str:
        """Return the claim (employee, date, claimed amount, description, document name) and a
        warning if the same document was also submitted in another claim."""
        claim = inputs.claims.get(claim_id)
        if claim is None:
            return f"Error: no claim with id {claim_id}."
        info = asdict(claim)
        if claim_id in inputs.duplicates:
            info["duplicate_warning"] = (
                f"The same document was also submitted in claim(s) {inputs.duplicates[claim_id]}."
            )
        return json.dumps(info, ensure_ascii=False)

    @tool
    def read_pdf(document: str) -> str:
        """Return the text of a PDF invoice or receipt. Pass the file name exactly as in the claim,
        for example 'document_761.pdf'."""
        found = inputs.documents.get(Path(document).name)
        if found is None:
            return f"Error: no document named {document!r}. Use the 'document' value from get_claim."
        return found.text or "(no text could be extracted from this PDF)"

    return [get_claim, read_pdf]

"""The facts the model must report about a claim, and the checks that they are usable."""

from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from .inputs import Claim, Document


class LineItem(BaseModel):
    description: str = Field(description="As printed on the document.")
    amount_eur: float = Field(description="Total for this line as printed. Negative on a credit note.")
    category: Literal["meal", "transport", "accommodation", "equipment", "software", "services", "other"]
    kind: Literal["regular", "alcohol", "personal", "public_transport", "taxi"]


class Facts(BaseModel):
    items: list[LineItem] = Field(min_length=1, description="Every line item on the document.")
    client_name: str | None = Field(
        default=None, description="The client who took part in a meal, exactly as written. Otherwise null.")
    nights: int | None = Field(
        default=None, ge=1, description="Number of nights, for overnight stays. Otherwise null.")
    purpose_note: str = Field(
        min_length=1, description="One sentence a person can read: what the purpose judgement is based on.")
    purpose: Literal["business", "unclear", "personal"]


class FactsError(Exception):
    """The reported facts can't be right. The message tells the model what to fix."""


def read_facts(submitted: dict, claim: Claim, document: Document) -> Facts:
    """Check what the model submitted against the claim and the document."""
    try:
        facts = Facts.model_validate(submitted)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in problem['loc'])}: {problem['msg']}" for problem in error.errors()
        )
        raise FactsError(f"The facts are not in the right form. {problems}") from error

    items_total = sum(item.amount_eur for item in facts.items)
    if document.total is not None and abs(items_total - document.total) > 0.01:
        raise FactsError(
            f"The items add up to {items_total:.2f} EUR but the document total is {document.total:.2f} EUR."
        )
    if facts.client_name:
        source = f"{claim.description} {document.text}".lower()
        if facts.client_name.lower() not in source:
            raise FactsError(f"The client name {facts.client_name!r} is not in the claim or the document.")
    return facts

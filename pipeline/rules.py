"""Applies the expense policy to the facts the model reported. Every decision is made here."""

from .facts import Facts, LineItem
from .inputs import Claim, Inputs

MEAL_LIMIT = 30             # EUR
CLIENT_MEAL_LIMIT = 80      # EUR, when the client is named
ROOM_LIMIT = 120            # EUR per night
WORK_PURCHASE_LIMIT = 200   # EUR; equipment, software and services above this are reviewed

WORK_PURCHASES = ("equipment", "software", "services")
NOT_REIMBURSED = {"alcohol": "alcohol", "personal": "for personal use"}


def apply_rules(claim_id: int, facts: Facts, inputs: Inputs) -> dict:
    """Turn the facts into the final results.csv row. The first group with a finding decides."""
    claim = inputs.claims[claim_id]
    printed_total = inputs.documents[claim.document].total
    amount = printed_total if printed_total is not None else total(facts.items)
    category = main_category(facts.items)

    for decision, reasons in (
        ("MANUAL_REVIEW", document_problems(claim, amount, inputs.duplicates.get(claim_id, []))),
        ("REJECTED", broken_rules(facts)),
        ("MANUAL_REVIEW", open_questions(facts)),
    ):
        if reasons:
            return result_row(claim_id, category, amount, decision, " ".join(reasons))
    return result_row(claim_id, category, amount, "APPROVED", approval_reason(category, facts))


def document_problems(claim: Claim, amount: float, duplicates: list[int]) -> list[str]:
    """Credit notes, duplicates and wrong amounts."""
    reasons = []
    if amount < 0 or claim.amount_eur < 0:
        reasons.append(f"The document is a credit note ({amount:.2f} EUR). The reviewer should check "
                       "whether the original purchase was reimbursed, so that the refund can be deducted.")
    if duplicates:
        others = ", ".join(str(other) for other in duplicates)
        reasons.append(f"The same document was also submitted in claim {others}. The reviewer should check "
                       "which claim is valid, so that it is paid only once.")
    if abs(amount - claim.amount_eur) > 0.005:
        reasons.append(f"The claim says {claim.amount_eur:.2f} EUR but the document total is {amount:.2f} EUR. "
                       "The reviewer should ask the employee about the difference.")
    return reasons


def broken_rules(facts: Facts) -> list[str]:
    """Reasons to reject."""
    allowed = reimbursable(facts.items)
    if not allowed:
        kinds = " or ".join(NOT_REIMBURSED[kind] for kind in dict.fromkeys(item.kind for item in facts.items))
        return [f"Everything on the receipt is {kinds} ({names(facts.items)}), which is not reimbursed."]
    if facts.purpose == "personal":
        return [f"{sentence(facts.purpose_note)} Personal expenses are not reimbursed."]

    reasons = []
    meals = total(in_category(allowed, "meal"))
    limit, limit_name = meal_limit(facts)
    if meals > limit:
        reasons.append(f"The meal costs {meals:.2f} EUR, over the {limit} EUR limit for {limit_name}.")
    room = room_per_night(facts)
    if room is not None and room > ROOM_LIMIT:
        reasons.append(f"The room costs {room:.2f} EUR per night, over the {ROOM_LIMIT} EUR limit.")
    return reasons


def open_questions(facts: Facts) -> list[str]:
    """Things a person has to look at."""
    reasons = []
    allowed = reimbursable(facts.items)
    excluded = [item for item in facts.items if item.kind in NOT_REIMBURSED]
    if excluded:
        reasons.append(f"The receipt includes {total(excluded):.2f} EUR that is not reimbursed ({names(excluded)}). "
                       f"The reviewer should check these items and approve at most {total(allowed):.2f} EUR.")
    if facts.purpose == "unclear" and not only_public_transport(facts):
        reasons.append(f"{sentence(facts.purpose_note)} The reviewer should ask the employee "
                       "what the expense was for.")
    if in_category(allowed, "accommodation") and facts.nights is None:
        reasons.append("The number of nights is not clear. The reviewer should check the price per night "
                       f"against the {ROOM_LIMIT} EUR limit.")
    purchases = total(in_category(allowed, *WORK_PURCHASES))
    if purchases > WORK_PURCHASE_LIMIT:
        reasons.append(f"Equipment, software and services cost {purchases:.2f} EUR, over the "
                       f"{WORK_PURCHASE_LIMIT} EUR limit for automatic approval. The reviewer should check "
                       "that the purchase was needed and agreed.")
    return reasons


def approval_reason(category: str, facts: Facts) -> str:
    if category == "meal":
        limit, limit_name = meal_limit(facts)
        cost = total(in_category(facts.items, "meal"))
        rule = f"The meal costs {cost:.2f} EUR, within the {limit} EUR limit for {limit_name}."
    elif category == "accommodation":
        rule = f"The room costs {room_per_night(facts):.2f} EUR per night, within the {ROOM_LIMIT} EUR limit."
    elif category in WORK_PURCHASES:
        cost = total(in_category(facts.items, *WORK_PURCHASES))
        rule = f"The cost of {cost:.2f} EUR is within the {WORK_PURCHASE_LIMIT} EUR limit for {category}."
    elif only_public_transport(facts):
        return "Public transport is always approved, and the amount matches the document."
    else:
        rule = "The expense breaks no rule in the policy."
    return f"{rule} {sentence(facts.purpose_note)}"


def failed_row(claim_id: int, problem: str, inputs: Inputs) -> dict:
    """The row for a claim the pipeline could not process."""
    claim = inputs.claims[claim_id]
    document = inputs.documents.get(claim.document)
    amount = document.total if document and document.total is not None else claim.amount_eur
    reasoning = f"Automatic processing failed: {problem}. The reviewer should check this claim by hand."
    return result_row(claim_id, "other", amount, "MANUAL_REVIEW", reasoning)


def result_row(claim_id: int, category: str, amount: float, decision: str, reasoning: str) -> dict:
    return {
        "id": claim_id,
        "category": category,
        "amount_eur": f"{amount:.2f}",
        "decision": decision,
        "reasoning": reasoning,
    }


# Small helpers

def main_category(items: list[LineItem]) -> str:
    """The category with the largest total. Amounts count without their sign, for credit notes."""
    totals: dict[str, float] = {}
    for item in items:
        totals[item.category] = totals.get(item.category, 0) + abs(item.amount_eur)
    return max(totals, key=totals.get)


def meal_limit(facts: Facts) -> tuple[int, str]:
    if facts.client_name:
        return CLIENT_MEAL_LIMIT, f"a meal with a client ({facts.client_name})"
    return MEAL_LIMIT, "a meal without a named client"


def room_per_night(facts: Facts) -> float | None:
    rooms = in_category(reimbursable(facts.items), "accommodation")
    return round(total(rooms) / facts.nights, 2) if rooms and facts.nights else None


def only_public_transport(facts: Facts) -> bool:
    return all(item.kind == "public_transport" for item in facts.items)


def reimbursable(items: list[LineItem]) -> list[LineItem]:
    return [item for item in items if item.kind not in NOT_REIMBURSED]


def in_category(items: list[LineItem], *categories: str) -> list[LineItem]:
    return [item for item in items if item.category in categories]


def total(items: list[LineItem]) -> float:
    return round(sum(item.amount_eur for item in items), 2)


def names(items: list[LineItem]) -> str:
    return ", ".join(item.description for item in items)


def sentence(text: str) -> str:
    return text.strip().rstrip(".") + "."

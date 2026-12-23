"""Tests for everything that is decided without AI. Run with: python -m unittest"""

import unittest

from pipeline.facts import Facts, FactsError, LineItem, read_facts
from pipeline.inputs import Claim, Document, Inputs, document_total, find_duplicates
from pipeline.rules import apply_rules


def item(amount, category, kind="regular"):
    return LineItem(description=f"{kind} {category}", amount_eur=amount, category=category, kind=kind)


def decide(*items, claimed=None, client=None, nights=None, purpose="business", duplicates=()):
    """The results.csv row for a claim with these items on its document."""
    total = sum(i.amount_eur for i in items)
    claim = Claim(1, "Ana", "2026-12-01", total if claimed is None else claimed, "A claim", "a.pdf")
    inputs = Inputs({1: claim}, {"a.pdf": Document("", "", total)}, {1: list(duplicates)} if duplicates else {})
    facts = Facts(items=items, client_name=client, nights=nights, purpose_note="A note.", purpose=purpose)
    return apply_rules(1, facts, inputs)


class DecisionTests(unittest.TestCase):
    def check(self, expected, *items, **details):
        row = decide(*items, **details)
        self.assertEqual(row["decision"], expected, row["reasoning"])
        if expected == "MANUAL_REVIEW":
            self.assertIn("reviewer should", row["reasoning"])

    def test_meal_limits(self):
        self.check("APPROVED", item(30, "meal"))
        self.check("REJECTED", item(30.01, "meal"))
        self.check("APPROVED", item(80, "meal"), client="Omega Ltd")
        self.check("REJECTED", item(80.01, "meal"), client="Omega Ltd")

    def test_room_limit_is_per_night(self):
        self.check("APPROVED", item(120, "accommodation"), nights=1)
        self.check("APPROVED", item(240, "accommodation"), nights=2)
        self.check("REJECTED", item(300, "accommodation"), nights=2)
        self.check("MANUAL_REVIEW", item(100, "accommodation"), nights=None)

    def test_dinner_and_parking_do_not_count_as_room(self):
        self.check("APPROVED", item(110, "accommodation"), item(20, "meal"), item(10, "transport"), nights=1)

    def test_work_purchases_over_200_are_reviewed(self):
        for category in ("equipment", "software", "services"):
            self.check("APPROVED", item(200, category))
            self.check("MANUAL_REVIEW", item(200.01, category))

    def test_transport(self):
        self.check("APPROVED", item(10, "transport", "public_transport"), purpose="unclear")
        self.check("APPROVED", item(10, "transport", "taxi"))
        self.check("MANUAL_REVIEW", item(10, "transport", "taxi"), purpose="unclear")
        self.check("REJECTED", item(10, "transport", "taxi"), purpose="personal")

    def test_alcohol_and_personal_items(self):
        self.check("REJECTED", item(12, "meal", "alcohol"), item(10, "meal", "alcohol"), client="Beta Ltd")
        self.check("REJECTED", item(60, "equipment", "personal"))
        self.check("MANUAL_REVIEW", item(5, "meal", "alcohol"), item(10, "meal"))

    def test_unclear_purpose_is_reviewed(self):
        self.check("MANUAL_REVIEW", item(60, "services"), purpose="unclear")

    def test_document_problems_come_first(self):
        self.check("MANUAL_REVIEW", item(-20, "equipment"))
        self.check("MANUAL_REVIEW", item(18, "meal"), duplicates=[23])
        self.check("MANUAL_REVIEW", item(10, "transport", "public_transport"), claimed=30)

    def test_row_uses_the_largest_category_and_the_document_total(self):
        row = decide(item(400, "equipment"), item(100, "software"), item(30, "services"), claimed=500)
        self.assertEqual((row["category"], row["amount_eur"]), ("equipment", "530.00"))


class InputTests(unittest.TestCase):
    def test_document_total(self):
        self.assertEqual(document_total("Mouse 1 -20.00 -20.00\nTOTAL -20.00 EUR"), -20)
        self.assertIsNone(document_total("no total here"))

    def test_duplicates_are_found_by_content(self):
        claims = {i: Claim(i, "Ana", "2026-12-01", 18, "Lunch", f"{i}.pdf") for i in (1, 2, 3)}
        documents = {"1.pdf": Document("Receipt 7", "a", 18), "2.pdf": Document("receipt  7", "b", 18),
                     "3.pdf": Document("Receipt 8", "c", 18)}
        self.assertEqual(find_duplicates(claims, documents), {1: [2], 2: [1]})


class FactsCheckTests(unittest.TestCase):
    claim = Claim(1, "Ana", "2026-12-01", 60, "Lunch with client, Omega Ltd", "a.pdf")
    document = Document("Terasa Restaurant", "", 60)

    def submit(self, amount=60, client="Omega Ltd", category="meal"):
        items = [{"description": "Lunch", "amount_eur": amount, "category": category, "kind": "regular"}]
        submitted = {"items": items, "client_name": client, "purpose_note": "A note.", "purpose": "business"}
        return read_facts(submitted, self.claim, self.document)

    def test_usable_facts_are_accepted(self):
        self.assertEqual(self.submit().client_name, "Omega Ltd")

    def test_wrong_facts_are_refused(self):
        for mistake in ({"amount": 50}, {"client": "Someone Else"}, {"category": "food"}):
            with self.subTest(mistake), self.assertRaises(FactsError):
                self.submit(**mistake)


if __name__ == "__main__":
    unittest.main()

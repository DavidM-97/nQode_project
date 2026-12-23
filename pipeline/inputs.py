"""Reads the claims and PDFs, and works out what can be known without AI."""

import csv
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import pypdf

from . import config


@dataclass(frozen=True)
class Claim:
    id: int
    employee: str
    submitted_date: str
    amount_eur: float
    description: str
    document: str  # PDF file name


@dataclass(frozen=True)
class Document:
    text: str
    file_hash: str       # changes when the PDF file changes; used by the cache
    total: float | None  # the printed "TOTAL ... EUR", if there is one


@dataclass(frozen=True)
class Inputs:
    claims: dict[int, Claim]
    documents: dict[str, Document]    # by file name
    duplicates: dict[int, list[int]]  # claim id -> other claims with the same document


def load_inputs() -> Inputs:
    claims = load_claims()
    documents = load_documents(claims)
    return Inputs(claims, documents, find_duplicates(claims, documents))


def load_claims() -> dict[int, Claim]:
    with config.CLAIMS_FILE.open(encoding="utf-8-sig", newline="") as f:
        return {
            int(row["id"]): Claim(
                id=int(row["id"]),
                employee=row["employee"],
                submitted_date=row["submitted_date"],
                amount_eur=float(row["amount_eur"]),
                description=row["description"],
                document=row["document"],
            )
            for row in csv.DictReader(f)
        }


def load_documents(claims: dict[int, Claim]) -> dict[str, Document]:
    """Every PDF named in the claims. Missing files are left out."""
    documents = {}
    for claim in claims.values():
        path = config.DOCS_DIR / claim.document
        if path.is_file():
            text = pdf_text(path)
            file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            documents[claim.document] = Document(text, file_hash, document_total(text))
    return documents


def pdf_text(path: Path) -> str:
    pages = pypdf.PdfReader(str(path)).pages
    return "\n".join(page.extract_text() or "" for page in pages).strip()


def document_total(text: str) -> float | None:
    """The printed total, e.g. 'TOTAL 22.00 EUR' or 'TOTAL -12.00 EUR'."""
    matches = re.findall(r"TOTAL\s+(-?\d+(?:\.\d+)?)\s*EUR", text)
    return float(matches[-1]) if matches else None


def find_duplicates(claims: dict[int, Claim], documents: dict[str, Document]) -> dict[int, list[int]]:
    """Claims whose documents contain the same text, even if the file names differ."""
    claims_by_text: dict[str, list[int]] = {}
    for claim in claims.values():
        if claim.document in documents:
            text = " ".join(documents[claim.document].text.split()).lower()
            claims_by_text.setdefault(text, []).append(claim.id)
    return {
        claim_id: [other for other in ids if other != claim_id]
        for ids in claims_by_text.values() if len(ids) > 1
        for claim_id in ids
    }

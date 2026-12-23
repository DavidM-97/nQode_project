"""Files the pipeline writes: the facts the model reported (cache) and results.csv."""

import csv
import json

from . import config
from .facts import Facts
from .inputs import Document
from .prompt import prompt_hash

COLUMNS = ["id", "category", "amount_eur", "decision", "reasoning"]


def load_facts(claim_id: int, document: Document) -> Facts | None:
    """The saved facts, unless the document, prompt, policy or model changed since."""
    path = config.CACHE_DIR / f"{claim_id}.json"
    if not path.exists():
        return None
    saved = json.loads(path.read_text(encoding="utf-8"))
    if saved.get("file_hash") != document.file_hash or saved.get("prompt_hash") != prompt_hash():
        return None
    return Facts.model_validate(saved["facts"])


def save_facts(claim_id: int, document: Document, facts: Facts) -> None:
    config.CACHE_DIR.mkdir(exist_ok=True)
    saved = {
        "file_hash": document.file_hash,
        "prompt_hash": prompt_hash(),
        "facts": facts.model_dump(),
    }
    path = config.CACHE_DIR / f"{claim_id}.json"
    path.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")


def write_results(rows: dict[int, dict]) -> None:
    with config.RESULTS_FILE.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows[claim_id] for claim_id in sorted(rows))

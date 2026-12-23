"""Goes through the claims one by one and keeps results.csv up to date."""

from . import config, storage
from .graph import NoAnswerError, build_graph, start_state
from .inputs import Inputs
from .llm import TEMPORARY_ERRORS, ModelClient
from .rules import failed_row


def run(inputs: Inputs, client: ModelClient, claim_ids: list[int],
        use_cache: bool = True, halt_on_error: bool = False) -> bool:
    """Process the given claims. Returns True if every one of them got a decision."""
    graph = build_graph(inputs, client)

    # results.csv always holds every claim with valid saved facts, not only the ones in this run.
    rows = cached_rows(inputs, graph)
    todo = [claim_id for claim_id in claim_ids if not (use_cache and claim_id in rows)]
    print(f"{len(claim_ids)} claim(s) selected, {len(claim_ids) - len(todo)} already cached, {len(todo)} to process.")
    for claim_id in claim_ids:
        if claim_id not in todo:
            show(rows[claim_id], note=" (cached)")

    failed = []
    failed_in_a_row = 0
    halted = False
    for claim_id in todo:
        try:
            rows[claim_id] = process_claim(claim_id, inputs, graph)
            failed_in_a_row = 0
        except Exception as error:  # one bad claim must not crash the run
            problem = str(error) or type(error).__name__
            print(f"claim {claim_id}: ERROR {type(error).__name__}: {problem}", flush=True)
            failed.append(claim_id)
            failed_in_a_row += 1
            if halt_on_error:
                halted = True
                break
            rows[claim_id] = failed_row(claim_id, short_problem(error), inputs)
        show(rows[claim_id])
        storage.write_results(rows)
        if failed_in_a_row >= config.MAX_FAILED_IN_A_ROW:
            halted = True
            break

    if rows:
        storage.write_results(rows)
    print(f"\n{config.RESULTS_FILE.name} has {len(rows)} of {len(inputs.claims)} claims. "
          f"Requests used: {client.requests}.")
    if failed:
        print(f"Failed claims: {failed}. They are not cached, so running again retries them.")
    if halted:
        print("The run stopped early.")
    return not failed


def cached_rows(inputs: Inputs, graph) -> dict[int, dict]:
    rows = {}
    for claim in inputs.claims.values():
        document = inputs.documents.get(claim.document)
        facts = storage.load_facts(claim.id, document) if document else None
        if facts:
            rows[claim.id] = graph.invoke(start_state(claim.id, cached=facts))["row"]
    return rows


def process_claim(claim_id: int, inputs: Inputs, graph) -> dict:
    claim = inputs.claims[claim_id]
    print(f"claim {claim_id}: processing {claim.document}", flush=True)
    if claim.document not in inputs.documents:
        raise FileNotFoundError(f"document {claim.document} was not found")
    result = graph.invoke(start_state(claim_id))
    storage.save_facts(claim_id, inputs.documents[claim.document], result["facts"])
    return result["row"]


def short_problem(error: Exception) -> str:
    """API errors carry a long technical message, which doesn't belong in results.csv."""
    if isinstance(error, (NoAnswerError, FileNotFoundError)):
        return str(error)
    if isinstance(error, TEMPORARY_ERRORS):
        return "the AI service was not available"
    return f"unexpected error ({type(error).__name__})"


def show(row: dict, note: str = "") -> None:
    print(f"claim {row['id']}: {row['decision']} | {row['category']} | {row['amount_eur']} EUR{note}")
    print(f"    {row['reasoning']}", flush=True)

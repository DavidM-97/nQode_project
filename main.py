"""Command line for the expense claim pipeline.

    python main.py                    all claims
    python main.py --ids 1,2,3        only these claims
    python main.py --limit 5          only the first 5 claims
    python main.py --no-cache         ask the model again even if its facts are saved
    python main.py --halt-on-error    stop at the first problem instead of retrying
"""

import argparse
import sys

from pipeline import config
from pipeline.inputs import load_inputs
from pipeline.llm import ModelClient, gemini
from pipeline.runner import run
from pipeline.tools import make_lookup_tools, submit_facts


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # names like Đorđe crash the default Windows encoding

    parser = argparse.ArgumentParser(description="Decides employee expense claims with Gemini and LangGraph.")
    parser.add_argument("--ids", help="comma-separated claim ids")
    parser.add_argument("--limit", type=int, help="only the first N claims")
    parser.add_argument("--no-cache", action="store_true", help="ignore the saved facts")
    parser.add_argument("--halt-on-error", action="store_true", help="stop at the first problem, without retrying")
    args = parser.parse_args()

    inputs = load_inputs()
    claim_ids = sorted(inputs.claims)
    if args.ids:
        claim_ids = sorted({int(part) for part in args.ids.split(",") if part.strip()})
        unknown = [claim_id for claim_id in claim_ids if claim_id not in inputs.claims]
        if unknown:
            parser.error(f"no such claim(s): {unknown}")
    claim_ids = claim_ids[: args.limit]

    tools = make_lookup_tools(inputs) + [submit_facts]
    client = ModelClient(gemini(tools), max_retries=0 if args.halt_on_error else config.MAX_RETRIES)
    ok = run(inputs, client, claim_ids, use_cache=not args.no_cache, halt_on_error=args.halt_on_error)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

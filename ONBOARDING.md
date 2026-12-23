# Onboarding

The pipeline reads employee expense claims, compares each one with its PDF receipt, and decides APPROVED, REJECTED or MANUAL_REVIEW. The decisions go into `results.csv`.

Two parts share the work:

- **The model (Gemini) reports facts.** It lists every item on the receipt with its category and marks alcohol and personal items. It also reports the client's name, the number of nights, and whether the business purpose is clear.
- **Code makes the decision** by applying the policy to those facts. The model never says approved or rejected.

They are split because the model got simple decisions wrong when it had to read, judge and decide in one go. It once sent a receipt with only beer and brandy to manual review instead of rejecting it.

## What happens to one claim

Claim 1 is an example: Petar claims 22.00 EUR for "Lunch with client, Beta Ltd".

```
runner.py      picks the claim, starts an empty conversation
   |
graph.py       agent   the model gets policy.md and "Claim id: 1. Process it now."
   |             |     it answers by calling a tool
   |           tools   get_claim(1)                   -> 22.00 EUR, "Lunch with client, Beta Ltd"
   |                   read_pdf("document_761.pdf")   -> draft beer 12.00, plum brandy 10.00
   |             |     after each tool, back to the agent
   |           check   the model calls submit_facts: two items, both alcohol
   |             |     code checks that the items add up to the receipt total and that the
   |             |     client's name really appears; if not, the model has to try again
   |           rules   every item is alcohol -> REJECTED
   |
storage.py     saves the facts in cache/1.json and updates results.csv
```

## How the decision is made

`rules.py` checks three groups in this order. The first group that finds something decides.

| Order | Result | Reasons |
|---|---|---|
| 1 | MANUAL_REVIEW | Credit note, duplicate document, claimed amount differs from the document |
| 2 | REJECTED | Only alcohol or personal items, personal purpose, meal or room over its limit |
| 3 | MANUAL_REVIEW | Some alcohol or personal items, unclear purpose, unknown number of nights, equipment, software and services over 200 EUR |
| - | APPROVED | Nothing found |

An unclear purpose doesn't matter for public transport, which the policy always approves.

The assignment doesn't say what to do when the purpose is unclear or the amounts differ. We chose MANUAL_REVIEW for both.

A claim normally takes three requests: one per tool call. All 40 claims take about 120 requests and at least 9 minutes, because requests are spaced 4.5 seconds apart to stay under the free limit.

## Where things are

| File | Job |
|---|---|
| `main.py` | Command-line options |
| `policy.md` | How to read a claim: what counts as a meal, as personal, as an unclear purpose. Sent to the model word for word |
| `pipeline/runner.py` | Goes through the claims and handles errors. **Start reading here.** |
| `pipeline/graph.py` | The LangGraph steps for one claim |
| `pipeline/prompt.py` | The instructions around the policy |
| `pipeline/tools.py` | The three tools the model can call |
| `pipeline/facts.py` | The facts the model must report, and the checks on them |
| `pipeline/rules.py` | The limits, the decision and the reasoning text |
| `pipeline/llm.py` | Requests to Gemini: spacing, retries, request cap |
| `pipeline/inputs.py` | Reads the claims and PDFs, finds duplicates |
| `pipeline/storage.py` | The cache and `results.csv` |
| `pipeline/config.py` | Paths, model name, request limits, API key |
| `tests/test_rules.py` | Tests for the rules and the checks on the facts |

## Running it

```
pip install -r requirements.txt

python main.py                    all claims
python main.py --ids 1,2,3        only these claims
python main.py --limit 5          only the first 5 claims
python main.py --no-cache         ask the model again even if its facts are saved
python main.py --halt-on-error    stop at the first problem instead of retrying

python -m unittest                run the tests, no API key or requests needed
```

The API key comes from `GOOGLE_API_KEY` (in the environment or a `.env` file), or from `super-secret-api-key.txt`. Git ignores both files.

## The cache

The facts for each claim are saved in `cache/`, so running again costs no requests for claims that are done. Saved facts are ignored if the PDF, the prompt, `policy.md`, the list of facts or the model name has changed.

- **Editing `policy.md`, `prompt.py` or `facts.py`** means asking the model about every claim again, about 120 requests.
- **Editing `rules.py`** costs nothing, because the rules run again on the saved facts.

`results.csv` is rewritten after every claim. It holds only claims whose saved facts are still valid, so it shrinks after a prompt change and fills up again as you run.

## When something goes wrong

| Problem | Normal run | With `--halt-on-error` |
|---|---|---|
| Gemini is busy or the per-minute limit is hit (503, 429) | Retries up to 5 times, waiting longer each time | Stops |
| The daily limit is used up | No retry, the claim fails | Stops |
| The model's facts don't pass the check | The model is told what's wrong and tries again | The same |
| Still no usable facts after 8 replies | The claim fails | Stops |

In a normal run, a failed claim gets a MANUAL_REVIEW row that says processing failed. It isn't cached, so the next run tries it again. Three failed claims in a row stop the run.

## Changing things

| To change | Edit |
|---|---|
| A limit, or what gets approved, rejected or reviewed | `pipeline/rules.py` |
| What counts as personal, unclear, a service and so on | `policy.md` |
| Which facts the model reports | `pipeline/facts.py` |
| The model, request speed or number of retries | `pipeline/config.py` |
| The order of steps, or a new step | `pipeline/graph.py` |

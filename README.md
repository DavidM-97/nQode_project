# Expense claim pipeline

A command-line pipeline that reads employee expense claims and their PDF receipts, and decides for each one: `APPROVED`, `REJECTED` or `MANUAL_REVIEW`. It writes the category, the amount in EUR, the decision and a short explanation to `results.csv`.

The AI makes the judgement calls: what was bought, whether it is personal, and whether the business purpose is believable. Code then applies the limits in the expense policy to those judgements, so the same facts always give the same decision.

## How to run it

You need Python 3.12 or newer and a Gemini API key, which is free from [aistudio.google.com/api-keys](https://aistudio.google.com/api-keys).

```
pip install -r requirements.txt
```

Set the key in one of these ways. Git ignores both files.

- the environment variable `GOOGLE_API_KEY`
- a file named `.env` containing `GOOGLE_API_KEY=your-key`
- a file named `super-secret-api-key.txt` containing only the key

Then run:

```
python main.py                    all claims
python main.py --ids 1,2,3        only these claims
python main.py --limit 5          only the first 5 claims
python main.py --no-cache         ask the model again even if its facts are saved
python main.py --halt-on-error    stop at the first problem instead of retrying
```

A full run takes about 120 requests and at least 9 minutes on the free tier. `results.csv` is rebuilt as claims are processed, so running only some claims first leaves only those in the file.

To run the tests, which need no API key:

```
python -m unittest
```

## Which AI model, and why

The pipeline uses Google's `gemini-flash-lite-latest`, called through LangGraph and LangChain.

- **It fits the free limits.** A full run uses about 120 of the roughly 500 free requests per day. The larger Flash models allow only about 20.
- **It supports tool calling**, which the pipeline uses to look up claims, read PDFs and receive the facts in a fixed form.
- **It is good enough for the job.** The receipts are short, the judgements are narrow and clearly defined, and code handles the arithmetic and the limits.

## How it arrives at its results

1. **Prepare, without AI.** The pipeline loads `claims.csv`, extracts the text and total from each PDF, and finds claims whose documents have the same text.
2. **Judge, with AI.** The model gets `policy.md`, which defines the categories and terms, and three tools. It calls `get_claim`, then `read_pdf`, then `submit_facts`.
3. **Check the answer.** The items must add up to the printed total, and a client's name must really appear in the claim or on the receipt. If not, the model is told what is wrong and tries again.
4. **Decide, in code.** `pipeline/rules.py` applies the policy and writes the explanation.

### What the AI judges

| Question | Example from the results |
|---|---|
| What was actually bought? | A workshop room rented from a car dealership is `services`, not `transport` (claim 36) |
| Is any item alcohol or personal? | A claimed "headset" was a game controller and a video game, so it is personal (claim 10) |
| Is the business purpose clear? | "misc" for "Services as agreed" doesn't say what was bought or why (claim 11) |
| Does the document support the claim? | A taxi to a "business meeting" at 03:10 on a Saturday is doubtful (claim 33) |

It also reports the client's name and the number of nights, and gives a one-sentence reason for its view of the purpose. That sentence is used in the final explanation.

### How the decision follows

The first group with a finding decides:

| Order | Decision | Findings |
|---|---|---|
| 1 | `MANUAL_REVIEW` | Credit note, duplicate document, claimed amount differs from the document |
| 2 | `REJECTED` | Only alcohol or personal items, a personal purpose, a meal or room over its limit |
| 3 | `MANUAL_REVIEW` | Some alcohol or personal items, an unclear purpose, an unknown number of nights, equipment, software and services over 200 EUR |
| - | `APPROVED` | No findings |

### Why it is split this way

In an earlier version, the model also gave the final decision, and it got clear cases wrong. It sent a receipt with only beer and brandy to manual review, although its own explanation said every item was alcohol. Rewording the prompt didn't fix that. The model judged the items correctly but applied the rule badly, so applying the rules moved to code. This also makes each decision easy to trace to a judgement and a rule.

### Where the policy left room

| Situation | Choice |
|---|---|
| The business purpose is unclear | `MANUAL_REVIEW`, because the employee may have a good explanation |
| The claimed amount differs from the document | `MANUAL_REVIEW`, and `amount_eur` is the document's total |
| The client's name is in the claim but not on the receipt | Accepted, because receipts rarely name guests |
| Alcohol or personal items mixed with other items | `MANUAL_REVIEW`, stating how much to exclude |
| Dinner or parking on a hotel bill | Not counted towards the limit per night |

### Rate limits and errors

- Requests are at least 4.5 seconds apart, which stays under 15 per minute.
- Temporary errors such as 429 and 503 are retried up to 5 times, with longer waits each time.
- A claim that still fails gets a `MANUAL_REVIEW` row saying that processing failed, and the run continues. After three failed claims in a row, the run stops.
- The facts for finished claims are saved in `cache/`, so running again continues where the last run stopped.

`ONBOARDING.md` explains the code file by file.

## What I would improve with more time

- **Try to disprove each decision.** A second AI step would look for a reason the decision is wrong. If the decision is solid, the attempt fails and it stands. If it finds a real problem, the claim is looked at again, and goes to manual review if the two still disagree. This would add about 40 requests to a full run, or fewer if it only checks claims that depend on a judgement.
- **Read scanned receipts.** The pipeline only reads text stored in the PDF. A photo or scan would need the image sent to the model.
- **Support other currencies.** All current documents are in EUR. Others would need the exchange rate for the date of the receipt.
- **Find near-duplicates.** Comparing the seller, receipt number, date and amount would also catch a second scan of the same receipt.

## Protecting against regressions

The tests in step 2 exist in `tests/`. The rest is a description of what I would add.

1. **A set of correct answers.** A person writes down the right category, amount, decision and facts for each of the 40 claims. Mistakes found in use are added as new cases.
2. **Tests for the rules, on every change.** These feed fixed facts into `rules.py` and check the decisions, including amounts exactly at a limit. They need no AI, so they are fast and free.
3. **A comparison for every prompt or model change.** The old and new versions both run on the full set, a few times each because the model's answers can vary. Comparing the facts as well as the decisions shows what the model misjudged.
4. **A clear bar for accepting a change.** A claim that should be rejected or reviewed must never become approved, since that pays out money wrongly. A person looks at any other difference.
5. **A fixed model version.** `gemini-flash-lite-latest` can change without notice. Production should name a specific version, and upgrades should go through the same comparison.

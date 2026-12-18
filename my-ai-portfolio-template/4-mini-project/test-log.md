# Test Log — Fact-to-Quiz Studio

## Test setup

- Test module: `tests/test_app.py` (Python `unittest`; no external API calls are needed).
- Sample dataset: `topic_facts.csv`.
- Model configured by the app: `llama-3.3-70b-versatile` by default (`GROQ_MODEL` can override it).
- API credentials: no real or confidential data is used by these tests; generation tests use a mocked Groq response.
- Execution status: **NOT RUN**, as requested. No pass/fail result is claimed.

## Test cases

| # | Input / scenario | Expected result | Status |
|---|---|---|---|
| 1 | Load the bundled sample CSV | Required columns and rows validate | Not run |
| 2 | Whitespace around headers and cell values | Headers/values are normalized | Not run |
| 3 | CSV missing required columns | Clear `ValueError` | Not run |
| 4 | Header-only/empty facts dataframe | Clear `ValueError` | Not run |
| 5 | Blank required field | Clear `ValueError` with row/field details | Not run |
| 6 | Duplicate headers after whitespace trimming | Clear `ValueError` | Not run |
| 7 | Duplicate `fact_id` values | Clear `ValueError` | Not run |
| 8 | Very short fact: `A stack is LIFO.` | Fact remains intact as input; no extra detail is inserted by validation | Not run |
| 9 | Contradictory rows: `The sample is hot.` / `The sample is cold.` | Both remain separate source rows; validation does not resolve factual contradictions | Not run |
| 10 | Malformed uploaded CSV | Clear `ValueError` identifying upload parsing failure | Not run |
| 11 | Valid mocked generated response | Four unique options, including the source fact as correct answer | Not run |
| 12 | Rejection response for unusable/ambiguous fact | Empty question response is rejected by output validation | Not run |
| 13 | Repeated option / correct answer among distractors | Generated options are rejected | Not run |
| 14 | Export one question to CSV | Correct option label points to the correct option cell | Not run |

## Prompt change and re-test

One change was made to the question-generation prompt: it now directs the model not
to invent missing details when a fact is too short, ambiguous, or internally
contradictory, and to return an unusable-question response instead.

**Improvement outcome: not verified.** The tests include an edge-case rejection
check, but tests were not run and no model was called, so there is no evidence yet
that the prompt change improves generated-question quality. Run the tests and
compare expert-rated outputs before claiming an improvement.

## Human review and rejection count

- Subject-expert verification: **pending**. No generated questions were produced
  for review. Have a subject expert assess at least 10 generated questions for
  correctness, clarity, and whether distractors are unambiguously wrong.
- Generated questions rejected: **not measured**. No generation or review run
  occurred, so the count cannot honestly be reported yet.

## Responsible AI checks

- Test fixtures use synthetic/general educational facts only; no personal or
  confidential data is included.
- Generation tests mock the model API; they do not expose credentials or send data
  to a third party.
- The prompt emphasizes source grounding and requests rejection instead of
  unsupported completion for insufficient or contradictory facts.
- Human verification remains necessary; structural tests cannot establish factual
  correctness or educational quality.

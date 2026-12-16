# Test Log — AI-39 Vehicle Fleet Maintenance Advisor

The following 10 test cases are included in `tests/test_app.py`. Run them locally with:
`python -m unittest discover -s tests -v`

| # | Test input / scenario | Expected result | Status |
|---|---|---|---|
| 1 | 10,000 km since service | Due by distance | Pending local run |
| 2 | Exactly 180 days since service | Due by time | Pending local run |
| 3 | Below both thresholds | Not due | Pending local run |
| 4 | Both thresholds reached | Due by distance and time | Pending local run |
| 5 | Missing service date | Flag and exclude invalid row | Pending local run |
| 6 | Current odometer below service odometer | Flag and exclude invalid row | Pending local run |
| 7 | Required column missing | Reject upload with clear error | Pending local run |
| 8 | Empty CSV | Reject upload with clear error | Pending local run |
| 9 | Exactly 10,000 km difference | Due | Pending local run |
| 10 | Exactly 180 days elapsed | Due | Pending local run |

Do not mark tests as passed until they have been run in the local environment.

## Prompt improvement / re-test
Baseline prompt: asks Groq for JSON containing `schedule` and `vehicle_ids`.
Improvement: explicitly instructs the model to include each supplied ID exactly once, no other IDs, and to use the exact JSON schema.
Re-test result: pending execution with a configured Groq API key. The application independently validates returned IDs and rejects mismatches, so an AI response cannot change the due list.

---
name: qe-test-report
description: Generates a plan-aligned HTML test report from saved QE test results. The report is structured around the original test plan — showing DAB summary, planned scenarios, category-level coverage, expected vs actual per plan item, and failure detail. No AI model used — pure Python rendering.
compatibility: Requires the dso-qe MCP server and saved test results from execute-api-tests or run-test-cycle.
metadata:
  author: dso-ai
  version: "2.0"
---

# QE Test Report

## When to use this skill
Use this skill to generate a standalone HTML report from saved test results. This is **Step 5** of the QE cycle. No AI tokens used.

The report is structured around the **original test plan** — not a flat pass/fail list. Results are grouped by plan category, each test case is linked to its plan item, and the summary shows planned coverage vs actual execution.

## Required Inputs

### Tool Arguments
- `test_name` (optional) — Filter by test name; uses most recent run if omitted
- `results_file` (optional) — Direct path to a results JSON file
- `results_dir` (optional) — Directory to search (default: `./qe-results`)
- `output_dir` (optional) — Where to save the HTML file (default: `./qe-reports`)

---

## Rules

1. **No AI model calls.** Pure Python template rendering only.
2. **Structure the report around the test plan.** Group results by plan category, not just a flat table.
3. **Show planned vs covered scenarios.** Each plan item shows whether it was covered and whether it passed.
4. **Always print the summary inline** — do not just return the file path.
5. **Always save the HTML file** and report its path.

---

## MCP Tools

| Step | MCP Tool | Description |
|------|----------|-------------|
| 1 | `qe_generate_html_report` | Read results + plan → render plan-aligned HTML report |

---

## Flow

**MCP tool call:**
```
qe_generate_html_report(
    test_name="$TEST_NAME",
    results_file="$RESULTS_FILE",
    results_dir="./qe-results",
    output_dir="./qe-reports"
)
```

The tool:
1. Locates the results JSON (by path or most recent match for `test_name`)
2. Reads the embedded test plan from the results file
3. Groups test results by plan category
4. Computes per-category pass rates and overall coverage
5. Renders the HTML report using the embedded template
6. Saves to `./qe-reports/report_{TEST_NAME}_{TIMESTAMP}.html`

---

## Report Structure

```
┌──────────────────────────────────────────────────────────────┐
│  DSO QE Test Report                                          │
│  POST https://api.example.com/users  · Iteration 1          │
│  Generated: 2026-04-15 14:30:22                              │
├──────────────────────────────────────────────────────────────┤
│  DAB Summary                                                 │
│  New endpoint for user registration. Accepts name and        │
│  email. Returns created user object with ID.                 │
├──────────────────────────────────────────────────────────────┤
│  Test Plan                                                   │
│  P001  positive   Valid payload returns 201           ✅     │
│  P002  negative   Missing name returns 400            ✅     │
│  P003  negative   Missing email returns 400           ✅     │
│  P004  auth       No auth token returns 401           ✅     │
│  P005  negative   Invalid email format returns 400    ✅     │
│  P006  boundary   Empty string name returns 400       ❌     │
│  P007  negative   Duplicate email returns 409         ✅     │
├──────────────────────────────────────────────────────────────┤
│  Execution Summary                                           │
│  Total: 7   Passed: 6   Failed: 1   Pass Rate: 86%          │
│  ████████████████████████████████░░░░░░  86%                │
├──────────────────────────────────────────────────────────────┤
│  Results by Category                                         │
│  positive   1/1  ██████████  100%                            │
│  negative   4/5  ████████░░   80%                            │
│  auth       1/1  ██████████  100%                            │
│  boundary   0/1  ░░░░░░░░░░    0%                            │
├──────────────────────────────────────────────────────────────┤
│  Expected vs Actual                                          │
│  Plan  │ TC     │ Scenario              │ Exp │ Act │ Result │
│  P001  │ TC001  │ Happy path            │ 201 │ 201 │ ✅     │
│  P002  │ TC002  │ Missing name          │ 400 │ 400 │ ✅     │
│  P003  │ TC003  │ Missing email         │ 400 │ 400 │ ✅     │
│  P004  │ TC004  │ Unauthorized          │ 401 │ 401 │ ✅     │
│  P005  │ TC005  │ Invalid email format  │ 400 │ 400 │ ✅     │
│  P006  │ TC006  │ Empty string name     │ 400 │ 200 │ ❌     │
│  P007  │ TC007  │ Duplicate email       │ 409 │ 409 │ ✅     │
├──────────────────────────────────────────────────────────────┤
│  Failure Detail                                              │
│  ❌ TC006 — P006 Empty string name                           │
│  Expected: 400                                               │
│  Actual:   200                                               │
│  Body:     {"id":3,"name":"","email":"alice@test.com"}       │
│  → API accepts empty string for name field.                  │
│    Consider adding server-side validation.                   │
└──────────────────────────────────────────────────────────────┘
```

---

## Error Handling

| Scenario | Behavior |
|---|---|
| No results file found | "No results for {test_name}. Run execute-api-tests first." |
| Results file has no test plan | Render flat pass/fail report, warn that plan data is missing |
| Output dir not writable | Print summary inline, warn file save failed |

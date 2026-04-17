---
name: run-test-cycle
description: Full QE test cycle. Step 1 collects DAB info and creates a detailed test plan (Bedrock). Step 2 generates JSON test cases from that plan (Bedrock). Step 3 executes via Python HTTP (no AI). Step 4 generates an HTML report structured around the test plan — showing plan coverage, category results, and pass/fail per planned scenario. Step 5 feeds failures back to Step 2 for regeneration (max 3 retries).
compatibility: Requires the dso-qe MCP server. Requires network access to Amazon Bedrock and the target API.
metadata:
  author: dso-ai
  version: "2.0"
---

# Run Test Cycle

## When to use this skill
Use this skill as the **primary QE workflow**. Provide feature information (endpoint, payload, headers) plus your JSON format file and policy standard. The skill builds a test plan first, generates test cases from it, executes them, and produces a report that maps back to the original plan.

```
[Step 1] Collect DAB info
         │
         ▼
[Step 2] Analyze + Create Test Plan          (Bedrock)
         │  → dab_summary
         │  → test_plan (categories, scenarios, risks)
         │  → Show plan to user ◀── user can review here
         │
         ▼
[Step 3] Generate JSON test cases from plan  (Bedrock)
         │  → each test case maps to a plan item
         │
         ▼
[Step 4] Execute via Python HTTP             (NO AI)
         ┌──────────┴──────────┐
       PASS                  FAIL
         │                     │
         ▼                     ▼
[Step 5] HTML Report    [Step 5] Regenerate failed    (Bedrock)
  ↳ plan-aligned               └─ back to Step 4 (max 3 retries)
  ↳ category coverage          └─ then Step 5
  ↳ pass/fail per plan item
```

**AI is used only in Steps 2, 3, and retry.**
Steps 4 (execution) and 5 (report) use zero AI tokens.

---

## Required Inputs

### Environment Variables
```bash
export AWS_REGION="ap-southeast-1"
export BEDROCK_MODEL_ID="us.anthropic.claude-opus-4-6-20250514"  # optional override
```

### Tool Arguments
- `base_url` (required) — API base URL
- `endpoint` (required) — Endpoint path
- `method` (required) — HTTP method
- `headers` (optional) — JSON string of request headers
- `payload` (optional) — JSON string of request body
- `format_file` (required) — Path to user-provided JSON format file
- `policy_file` (required) — Path to user-provided policy standard file
- `max_retries` (optional) — Max regeneration attempts on failure (default: 3)

---

## Rules

1. **Step 2 must complete before Step 3.** The test plan is the input for test case generation — never skip it.
2. **Show the test plan to the user after Step 2** before proceeding. The plan is the source of truth for what gets tested.
3. **Each generated test case must reference a plan item ID.** The `plan_ref` field in the test case links it to the plan.
4. **The HTML report must follow the plan structure**, not just list pass/fail. Group results by plan category. Show planned vs actual coverage.
5. **Never use AI in Steps 4 or 5.** Execution and report rendering are Python only.
6. **Max 3 retry iterations.** After 3 attempts, stop and generate the final report with remaining failures noted.
7. **Stop on MCP tool failure** (`exit_code: 1`). Report the error clearly.

---

## MCP Tools

| Step | MCP Tool | AI? | Description |
|------|----------|-----|-------------|
| 2 | `qe_analyze_and_plan` | ✅ Bedrock | Analyze DAB info → DAB summary + detailed test plan |
| 3 | `qe_generate_test_cases` | ✅ Bedrock | Generate JSON test cases mapped to plan items |
| 3 | `qe_save_json_file` | ❌ | Save generated JSON to disk |
| 4 | `qe_execute_tests` | ❌ | Python HTTP — read JSON, run requests, compare |
| 4 | `qe_save_results` | ❌ | Save results to disk |
| 5 | `qe_generate_html_report` | ❌ | Render plan-aligned HTML report |
| retry | `qe_generate_test_cases` | ✅ Bedrock | Regenerate only failed test cases |

---

## Flow

### Step 1: Collect DAB Information

Gather from the user:
- `base_url`, `endpoint`, `method`
- `headers` — especially auth
- `payload` — request body for POST/PUT/PATCH
- `format_file` — path to JSON format standard
- `policy_file` — path to testing policy

If any required field is missing, ask the user before proceeding.

---

### Step 2: Analyze DAB + Create Test Plan

**MCP tool call:**
```
qe_analyze_and_plan(
    base_url="$BASE_URL",
    endpoint="$ENDPOINT",
    method="$METHOD",
    headers="$HEADERS_JSON",
    payload="$PAYLOAD_JSON"
)
```

Bedrock produces:
- `dab_summary` — 2–4 sentence description of what the endpoint does
- `test_plan` — ordered list of test scenarios with IDs, categories, descriptions, and risk level
- `test_name` — derived identifier (e.g., `POST_users`)

**Example test plan output:**
```json
{
  "dab_summary": "New endpoint for user registration. Accepts name and email. Returns created user with ID.",
  "test_name": "POST_users",
  "test_plan": [
    { "id": "P001", "category": "positive",  "scenario": "Valid payload returns 201 with user object", "risk": "high" },
    { "id": "P002", "category": "negative",  "scenario": "Missing name field returns 400",             "risk": "high" },
    { "id": "P003", "category": "negative",  "scenario": "Missing email field returns 400",            "risk": "high" },
    { "id": "P004", "category": "auth",      "scenario": "No auth token returns 401",                  "risk": "high" },
    { "id": "P005", "category": "negative",  "scenario": "Invalid email format returns 400",           "risk": "medium" },
    { "id": "P006", "category": "boundary",  "scenario": "Empty string name returns 400",              "risk": "low" },
    { "id": "P007", "category": "negative",  "scenario": "Duplicate email returns 409",                "risk": "medium" }
  ]
}
```

**Show the test plan to the user.** This is the contract for what gets tested.

**exit_code 0** = success, **exit_code 1** = abort.

---

### Step 3: Generate JSON Test Cases from Plan

**MCP tool call:**
```
qe_generate_test_cases(
    dab_summary="$DAB_SUMMARY",
    base_url="$BASE_URL",
    endpoint="$ENDPOINT",
    method="$METHOD",
    headers="$HEADERS_JSON",
    payload="$PAYLOAD_JSON",
    format_file="$FORMAT_FILE",
    policy_file="$POLICY_FILE",
    test_plan="$TEST_PLAN_JSON",
    iteration=1,
    failed_cases=null
)
```

Bedrock generates one test case per plan item. Each test case includes a `plan_ref` field linking it to its plan item ID.

**Then save:**
```
qe_save_json_file(
    content="$GENERATED_JSON",
    test_name="$TEST_NAME",
    iteration=1,
    output_dir="./qe-tests"
)
```

Saved to: `./qe-tests/TC_{TEST_NAME}_iter{N}_{YYYYMMDD}.json`

**Report to user:** File path + table of test cases with their plan references.

---

### Step 4: Execute Test Cases (Python — No AI)

**MCP tool call:**
```
qe_execute_tests(
    test_file_path="$TEST_FILE_PATH"
)
```

Python script reads the JSON and for each test case:
1. Sends the HTTP request
2. Compares actual status code vs expected
3. Checks body assertions if defined
4. Records `PASS` or `FAIL` with actual response

**Routing:**
- All passed → **Step 5** (report)
- Any failed → **Retry** (regenerate) → back to **Step 4** → **Step 5**

---

### Step 5: Generate HTML Report (No AI)

**MCP tool call:**
```
qe_generate_html_report(
    test_results="$RESULTS_JSON",
    test_plan="$TEST_PLAN_JSON",
    test_name="$TEST_NAME",
    dab_summary="$DAB_SUMMARY",
    endpoint_info="$ENDPOINT_INFO_JSON",
    iteration=$ITERATION,
    output_dir="./qe-reports"
)
```

The report is structured around the **test plan**, not just a flat pass/fail list:

```
┌────────────────────────────────────────────────────────┐
│  Header: endpoint + iteration + timestamp              │
├────────────────────────────────────────────────────────┤
│  DAB Summary                                           │
├────────────────────────────────────────────────────────┤
│  Test Plan  (what was planned)                         │
│  P001 positive  Valid payload → 201          [covered] │
│  P002 negative  Missing name → 400           [covered] │
│  P007 negative  Duplicate email → 409        [covered] │
├────────────────────────────────────────────────────────┤
│  Execution Summary                                     │
│  Total: 7  |  Passed: 6  |  Failed: 1  |  Rate: 86%  │
├────────────────────────────────────────────────────────┤
│  Results by Category                                   │
│  positive  1/1  ██████████  100%                       │
│  negative  4/5  ████████░░   80%                       │
│  auth      1/1  ██████████  100%                       │
│  boundary  0/1  ░░░░░░░░░░    0%                       │
├────────────────────────────────────────────────────────┤
│  Expected vs Actual  (plan item → test result)         │
│  P001 TC001  Happy path       201 → 201  ✅ PASS       │
│  P002 TC002  Missing name     400 → 400  ✅ PASS       │
│  P006 TC006  Empty name       400 → 200  ❌ FAIL       │
├────────────────────────────────────────────────────────┤
│  Failure Detail                                        │
│  TC006 — Expected 400, got 200                         │
│  Actual body: {"id":3,"name":""}                       │
└────────────────────────────────────────────────────────┘
```

Saved to: `./qe-reports/report_{TEST_NAME}_iter{N}_{TIMESTAMP}.html`

**Always print the summary table inline** in the response.

---

### Retry: Regenerate Failed Cases

When Step 4 has failures and `iteration < max_retries`:

```
qe_generate_test_cases(
    ...
    test_plan="$TEST_PLAN_JSON",
    iteration=$NEXT_ITERATION,
    failed_cases="$FAILED_CASES_JSON"
)
```

Bedrock receives the failed test cases with their actual responses and regenerates only those cases. Passed cases are merged and preserved.

**Stop condition:** `failed == 0` OR `iteration >= max_retries`.
After stopping, always run Step 5 to produce the final report.

---

## Output to User

### After Step 2 — Test Plan
```
DAB Summary:
New endpoint for user registration. Accepts name and email. Returns created user with ID.

Test Plan — 7 scenarios:
  P001  positive   Valid payload returns 201 with user object        [high]
  P002  negative   Missing name field returns 400                    [high]
  P003  negative   Missing email field returns 400                   [high]
  P004  auth       No auth token returns 401                         [high]
  P005  negative   Invalid email format returns 400                  [medium]
  P006  boundary   Empty string name returns 400                     [low]
  P007  negative   Duplicate email returns 409                       [medium]

Proceeding to generate test cases...
```

### After Step 3 — Test Cases Generated
```
7 test cases generated → ./qe-tests/TC_POST_users_iter1_20260415.json

  TC001  P001  Happy path - valid payload
  TC002  P002  Missing required field - name
  TC003  P003  Missing required field - email
  TC004  P004  Unauthorized - no auth token
  TC005  P005  Invalid email format
  TC006  P006  Empty string name
  TC007  P007  Duplicate email

Executing...
```

### After Step 4 — Execution
```
Iteration 1/3 — 7 test cases executed

  ✓ 6 passed   ✗ 1 failed

Generating HTML report...
```

### After Step 5 — Report
```
HTML report saved: ./qe-reports/report_POST_users_iter1_20260415_143022.html

Category breakdown:
  positive   1/1  100%
  negative   4/5   80%   ← 1 failure
  auth       1/1  100%
  boundary   0/1    0%   ← TC006 failed
```

---

## Error Handling

| Scenario | Behavior |
|---|---|
| `format_file` not found | Abort — ask user for correct path |
| `policy_file` not found | Abort — ask user for correct path |
| Bedrock unavailable | Steps 2/3/retry fail — report AWS error |
| Target API unreachable | Step 4 fails — report connection error |
| Max retries reached | Generate final report, note remaining failures |

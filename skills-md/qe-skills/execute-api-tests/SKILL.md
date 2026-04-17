---
name: execute-api-tests
description: Executes an existing JSON test case file against a live API using a Python script. No AI model is used — pure HTTP execution. Reads the JSON file, makes HTTP requests per test case, compares actual vs expected, and returns pass/fail results. Used standalone or as Step 4 within run-test-cycle.
compatibility: Requires the dso-qe MCP server and a valid JSON test case file.
metadata:
  author: dso-ai
  version: "2.0"
---

# Execute API Tests

## When to use this skill
Use this skill when you already have a JSON test case file and want to run it against the live API. This is **Step 4** of the QE cycle — no Bedrock, no AI, just Python HTTP execution.

**This skill uses zero AI tokens.**

## Required Inputs

### Tool Arguments
- `test_file_path` (required) — Path to the `.json` test case file
- `base_url_override` (optional) — Override the `base_url` from the JSON file (e.g., switch env)
- `headers_override` (optional) — JSON string to override common headers (e.g., refresh auth token)

---

## Rules

1. **Never call Bedrock or any AI model.** Pure Python HTTP execution only.
2. **Read the JSON file exactly as provided.** Do not modify test cases before running.
3. **Run ALL test cases.** Do not skip cases.
4. **Always return results for every test case**, even if the request errors out.
5. **Stop and report** if the test file is invalid JSON or does not match the expected schema.
6. **Show the comparison table** in the response.

---

## MCP Tools

| Step | MCP Tool | Description |
|------|----------|-------------|
| 1 | `qe_execute_tests` | Python script reads JSON file, runs HTTP calls, returns results |

---

## Flow

### Step 1: Execute

**MCP tool call:**
```
qe_execute_tests(
    test_file_path="$TEST_FILE_PATH",
    base_url_override="$BASE_URL_OVERRIDE",
    headers_override="$HEADERS_OVERRIDE_JSON"
)
```

The Python script:
1. Reads the JSON test case file
2. Resolves `base_url` (from file or override)
3. Merges `common_headers` with `headers_override` from each test case (null values remove a header)
4. For each test case:
   - Sends the HTTP request
   - Records actual status code
   - Records actual response body (truncated to 1000 chars)
   - Compares actual vs expected:
     - `status_code` match
     - `body_contains_keys` — all keys present in actual body
     - `body_match` — each key-value pair matches in actual body
   - Marks `PASS` or `FAIL`
5. Returns full results JSON

**Output:**
```json
{
  "exit_code": 0,
  "test_file": "./qe-tests/TC_POST_users_iter1_20260415.json",
  "total": 5,
  "passed": 4,
  "failed": 1,
  "results": [
    {
      "id": "TC001",
      "name": "Happy path - valid payload",
      "status": "PASS",
      "expected_status": 201,
      "actual_status": 201,
      "actual_body": "{\"id\":1,\"name\":\"Alice\"}",
      "failure_reason": null
    }
  ]
}
```

---

## Output to User

### Summary
```
Executed: ./qe-tests/TC_POST_users_iter1_20260415.json
✓ 4 passed   ✗ 1 failed   (5 total)
```

### Comparison Table

| ID | Test Name | Expected | Actual | Result |
|----|-----------|----------|--------|--------|
| TC001 | Happy path | 201 | 201 | PASS |
| TC002 | Missing name | 400 | 400 | PASS |
| TC003 | Unauthorized | 401 | 401 | PASS |
| TC004 | Invalid type | 400 | 200 | FAIL |
| TC005 | Duplicate | 409 | 409 | PASS |

For FAIL rows: show actual response body and failure reason.

---

## Error Handling

| Scenario | Behavior |
|---|---|
| Test file not found | Abort: "Test file not found: {path}" |
| Invalid JSON in file | Abort: "Invalid JSON: {parse error}" |
| API host unreachable | Mark affected tests as ERROR with connection message |
| Request timeout | Mark as ERROR with timeout message |
| `body_contains_keys` check fails | Mark as FAIL, show which keys are missing |

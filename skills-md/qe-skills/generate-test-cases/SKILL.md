---
name: generate-test-cases
description: Generates a JSON test case file for an API endpoint using Amazon Bedrock. Takes DAB summary, the user-provided JSON format file, and the user-provided policy standard as inputs. Outputs a .json file strictly conforming to the user's format. Also handles Step 6 retry — regenerates only failed test cases when given failure data.
compatibility: Requires the dso-qe MCP server. Requires network access to Amazon Bedrock.
metadata:
  author: dso-ai
  version: "2.0"
---

# Generate Test Cases

## When to use this skill
Use this skill when you need **only** the test case generation step (Step 3 of the full cycle), without running the tests. Also used internally by `run-test-cycle` for Step 3 and Step 6.

Provide the endpoint details, your JSON format file, and your policy file. Bedrock generates a `.json` test case file that conforms exactly to your format.

## Required Inputs

### Environment Variables
```bash
export AWS_REGION="ap-southeast-1"
export BEDROCK_MODEL_ID="us.anthropic.claude-opus-4-6-20250514"  # optional
```

### Tool Arguments
- `base_url` (required) — API base URL
- `endpoint` (required) — Endpoint path
- `method` (required) — HTTP method
- `headers` (optional) — JSON string of request headers
- `payload` (optional) — JSON string of request body
- `format_file` (required) — Path to user-provided JSON format file (defines test case schema)
- `policy_file` (required) — Path to user-provided policy standard file (defines required scenarios)
- `dab_summary` (optional) — Pre-generated DAB summary; if absent, Bedrock derives it from endpoint info
- `iteration` (optional) — Iteration number for retry runs (default: 1)
- `failed_cases` (optional) — JSON string of failed test cases from Step 4 (for Step 6 retry)
- `output_dir` (optional) — Where to save the JSON file (default: `./qe-tests`)

---

## Rules

1. **Read `format_file` and `policy_file` before calling Bedrock.** Pass their full content in the prompt.
2. **Generated JSON must strictly follow the user's format.** Bedrock must not invent fields outside the format schema.
3. **On retry (Step 6):** Regenerate ONLY the failed test cases. Keep passed cases unchanged. Merge and save as a new iteration file.
4. **Always call `qe_save_json_file`** after generation.
5. **Stop on failure** (`exit_code: 1`).
6. **Report the saved file path** and list all test case IDs + names to the user.

---

## MCP Tools

| Step | MCP Tool | Description |
|------|----------|-------------|
| 1 | `qe_generate_test_cases` | Call Bedrock with DAB summary + format + policy → JSON test cases |
| 2 | `qe_save_json_file` | Save generated JSON to disk |

---

## Flow

### Step 1: Generate via Bedrock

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
    iteration=$ITERATION,
    failed_cases="$FAILED_CASES_JSON"
)
```

The MCP tool:
1. Reads `format_file` content from disk
2. Reads `policy_file` content from disk
3. Builds a Bedrock prompt with: DAB summary + endpoint info + format schema + policy rules
4. Calls Bedrock → receives raw JSON test case content
5. Validates JSON structure against the format schema
6. Returns `test_content` (JSON string) and `test_cases` list

**exit_code 0** = success, **exit_code 1** = abort.

### Step 2: Save JSON File

**MCP tool call:**
```
qe_save_json_file(
    content="$TEST_CONTENT",
    test_name="$TEST_NAME",
    iteration=$ITERATION,
    output_dir="./qe-tests"
)
```

Saves to: `./qe-tests/TC_{TEST_NAME}_iter{N}_{YYYYMMDD}.json`

**exit_code 0** = success, **exit_code 1** = abort.

---

## Retry Behaviour (Step 6)

When `failed_cases` is provided, Bedrock receives the failed test cases **with their actual API responses** and regenerates only those cases. The prompt instructs Bedrock to:
- Review what the actual response was vs what was expected
- Correct the `expected` block if the API behaviour is valid
- Fix the `payload` or `headers_override` if the test case was badly formed
- Keep the same `id` for traceability

The MCP tool merges the regenerated cases with the unchanged passed cases and returns a complete updated suite.

---

## Error Handling

| Scenario | Behavior |
|---|---|
| `format_file` not found | Abort with: "format_file not found: {path}" |
| `policy_file` not found | Abort with: "policy_file not found: {path}" |
| Bedrock returns invalid JSON | Retry once; abort on second failure |
| Generated JSON missing required fields | Abort with field names that are missing |

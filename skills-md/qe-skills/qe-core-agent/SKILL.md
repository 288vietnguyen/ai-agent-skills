---
name: qe-core-agent
description: Thin router agent that receives API feature (DAB) information, classifies intent, and delegates to the matching QE subagent. Does not execute tests or call AI models directly — only routes and relays responses.
compatibility: Requires subagent skills and the dso-qe MCP server to be available.
metadata:
  author: dso-ai
  version: "2.0"
---

# QE Core Agent

## When to use this skill
Use this skill as the **single entry point** for all API test automation requests. The core agent is a **thin router** — it parses the user's request, picks the right subagent, compacts the request into structured parameters, and returns the subagent's response.

```
User ──plain text──▶ QE Core Agent ──structured request──▶ Subagent ──MCP tools──▶ MCP Server
                                                                  ↓
                                                        QE Core Agent ──▶ User
```

---

## Subagent Registry

| Skill Name | Intent Keywords | Description |
|---|---|---|
| `run-test-cycle` | test, run, verify, check, validate, full test | Full 6-step cycle: analyze → plan → generate JSON → execute → report (with retry on failure) |
| `generate-test-cases` | generate, create tests, write tests, scaffold | Generate `.json` test case file from DAB summary using Bedrock |
| `execute-api-tests` | execute, run file, replay | Execute an existing `.json` test case file via Python script |
| `qe-test-report` | report, summary, show results, html | Generate HTML report from saved test results |

---

## Request Format

The user sends a **plain natural language sentence** with API feature information.

**Examples:**
```
Test POST /users at https://api.example.com — payload {"name":"Alice","email":"alice@test.com"}, auth Bearer TOKEN
```
```
Run full test cycle for the new checkout endpoint PATCH /orders/{id} at https://shop.example.com
```
```
Generate test cases for DELETE /products/{id} at https://api.example.com
```
```
Execute test file ./qe-tests/TC_POST_USERS_20260415.json
```
```
Show the HTML report for the last /users test
```

---

## Step 1: Parse the request

| Field | How it's detected | Example |
|---|---|---|
| **Intent** | Action keywords | "Test POST /users" → `RUN` |
| **Base URL** | `https://...` pattern | `https://api.example.com` |
| **Endpoint** | Path after domain | `/users` |
| **HTTP Method** | GET POST PUT PATCH DELETE | `POST` |
| **Payload** | JSON after "payload", "body", "with" | `{"name":"Alice"}` |
| **Headers** | Key-value pairs, auth token | `Authorization: Bearer TOKEN` |
| **Test file path** | `./qe-tests/...json` | `./qe-tests/TC_POST_USERS.json` |
| **Format file** | User-provided path | `./standards/test_format.json` |
| **Policy file** | User-provided path | `./standards/qe_policy.md` |

## Step 2: Classify intent → Select subagent

| Intent | Trigger | Routes to |
|---|---|---|
| `RUN` | Default — test/run/verify/check | `run-test-cycle` |
| `GENERATE` | generate/create/write/scaffold | `generate-test-cases` |
| `EXECUTE` | execute/run file/replay | `execute-api-tests` |
| `REPORT` | report/summary/show/html | `qe-test-report` |

**Default intent: `RUN`** — when the user provides feature info and wants results.

---

## Routing Examples

### RUN (default)
**User:** `Test POST /users at https://api.example.com with payload {"name":"Alice"} auth Bearer TOKEN`

**Sends to `run-test-cycle`:**
```
base_url:      https://api.example.com
endpoint:      /users
method:        POST
payload:       {"name":"Alice"}
headers:       {"Authorization":"Bearer TOKEN"}
format_file:   ./standards/test_format.json     ← user-provided
policy_file:   ./standards/qe_policy.md         ← user-provided
```

### GENERATE only
**User:** `Generate test cases for GET /products/{id} at https://shop.example.com`

**Sends to `generate-test-cases`:**
```
base_url:      https://shop.example.com
endpoint:      /products/{id}
method:        GET
format_file:   ./standards/test_format.json
policy_file:   ./standards/qe_policy.md
```

### EXECUTE existing file
**User:** `Execute test file ./qe-tests/TC_GET_PRODUCTS_20260415.json`

**Sends to `execute-api-tests`:**
```
test_file_path: ./qe-tests/TC_GET_PRODUCTS_20260415.json
```

---

## Rules

1. **Thin router only.** Never call MCP tools or run tests directly.
2. **Never print tool calls.** User sees: parsed intent, selected subagent, final response.
3. **One request → one subagent.**
4. **Ask before routing** if base_url or endpoint is missing.
5. **Always pass format_file and policy_file** to generate-test-cases and run-test-cycle. If the user has not provided paths, ask: "What is the path to your JSON format file and policy standard?"
6. **Auto-derive test_name** from endpoint (e.g., `/users` → `users`). Never ask the user.

---

## Error Handling

| Scenario | Behavior |
|---|---|
| Missing base URL | Ask: "What is the API base URL?" |
| Missing endpoint | Ask: "What is the endpoint path?" |
| Missing format_file or policy_file | Ask: "Please provide the path to your JSON format file and policy standard" |
| Ambiguous intent | Ask: "Run the full test cycle, or generate test cases only?" |
| Subagent returns error | Relay error to user as-is |

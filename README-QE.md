# DSO QE Skill

Automated API test generation and execution for new feature changes (DAB).
AI generates JSON test cases; Python executes them — keeping token usage minimal and results deterministic.

---

## How it works

```
User (endpoint info + format file + policy file)
        │
        ▼
┌──────────────────┐
│  qe-core-agent   │  ← thin router
└────────┬─────────┘
         │
         ▼
┌──────────────────────────────────────────────────────────────────┐
│  run-test-cycle                                                  │
│                                                                  │
│  Step 1   Collect DAB info                                       │
│  Step 2   Analyze DAB + Create Test Plan        (Bedrock)        │
│             → dab_summary                                        │
│             → test_plan  (P001…Pnnn, category, scenario, risk)   │
│             → Show plan to user ◀── review point                 │
│  Step 3   Generate .json test cases from plan   (Bedrock)        │
│             → each test case has a plan_ref field                │
│  Step 4   Execute HTTP requests                 (Python)         │  ← zero AI tokens
│  Step 5   HTML report — structured by plan      (Python)         │  ← zero AI tokens
│             → DAB summary                                        │
│             → Test plan with coverage status                     │
│             → Results by category (pass rate per category)       │
│             → Expected vs actual linked to plan items            │
│             → Failure detail                                     │
│  Retry    Regenerate failed cases               (Bedrock)        │
│           └─ back to Step 4  (max 3 iterations)                  │
└──────────────────────────────────────────────────────────────────┘
```

**The test plan is the backbone.** Test cases are generated from plan items. The report maps every result back to its plan item and shows category-level coverage.

**AI (Bedrock) is used only in Steps 2, 3, and retry.**
Steps 4 and 5 are zero-token — pure Python HTTP execution and HTML rendering.

---

## Agents

| Agent | Role |
|---|---|
| `qe-core-agent` | Entry point. Parses intent, routes to the right subagent. |
| `run-test-cycle` | Full 6-step workflow with retry loop. Primary agent. |
| `generate-test-cases` | Step 3 only — generates a `.json` test case file from DAB info. |
| `execute-api-tests` | Step 4 only — executes an existing `.json` test file via Python HTTP. No AI. |
| `qe-test-report` | Step 5 only — generates an HTML report from saved results. No AI. |

---

## MCP Tools

| Tool | Step | AI | Description |
|---|---|---|---|
| `qe_analyze_and_plan` | 1–2 | ✅ Bedrock | Summarize DAB context and create test plan |
| `qe_generate_test_cases` | 3, 6 | ✅ Bedrock | Generate JSON test cases using your format + policy files |
| `qe_save_json_file` | 3 | ❌ | Save generated JSON to `./qe-tests/` |
| `qe_execute_tests` | 4 | ❌ | Read JSON file, run HTTP requests, compare actual vs expected |
| `qe_save_results` | 4 | ❌ | Save execution results to `./qe-results/` |
| `qe_generate_html_report` | 5 | ❌ | Render colour-coded HTML report to `./qe-reports/` |

---

## File Structure

```
DSO-AI/
├── mcp-server/
│   └── dso_qe_server.py              # All QE MCP tools
│
├── skills-md/qe-skills/
│   ├── qe-core-agent/SKILL.md
│   ├── run-test-cycle/SKILL.md
│   ├── generate-test-cases/SKILL.md
│   ├── execute-api-tests/SKILL.md
│   └── qe-test-report/SKILL.md
│
├── standards/                         # YOU provide these two files
│   ├── test_format.json               # JSON schema all test cases must follow
│   └── qe_policy.md                   # Testing rules — required categories, naming, assertions
│
├── qe-tests/                          # Auto-created — generated test case files
│   └── TC_{NAME}_iter{N}_{DATE}.json
│
├── qe-results/                        # Auto-created — execution results
│   └── results_{NAME}_iter{N}_{TIMESTAMP}.json
│
└── qe-reports/                        # Auto-created — HTML reports
    └── report_{NAME}_iter{N}_{TIMESTAMP}.html
```

---

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Set environment variables

```bash
# Required — AWS credentials for Bedrock
export AWS_REGION="ap-southeast-1"
export AWS_ACCESS_KEY_ID="..."
export AWS_SECRET_ACCESS_KEY="..."

# Optional
export BEDROCK_MODEL_ID="us.anthropic.claude-opus-4-6-20250514"
export QE_REQUEST_TIMEOUT="30"    # HTTP timeout per test case in seconds
```

### 3. Provide your standards files

Two files are required before running the skill. The AI reads these at runtime and generates test cases that conform to them.

**`standards/test_format.json`**
Defines the JSON schema for test case files — fields, structure, and data types Bedrock must follow.

**`standards/qe_policy.md`**
Defines testing rules — required scenario categories (positive, negative, auth, boundary), naming conventions, and assertion standards.

### 4. Start the MCP server

```bash
python3 mcp-server/dso_qe_server.py
```

---

## Usage

### Full test cycle (most common)

Send the feature info to `qe-core-agent`:

```
Test POST /users at https://api.example.com
  payload: {"name": "Alice", "email": "alice@test.com"}
  headers: Authorization: Bearer TOKEN
  format:  ./standards/test_format.json
  policy:  ./standards/qe_policy.md
```

What happens:
1. Bedrock analyzes the endpoint and produces a DAB summary + test plan
2. Bedrock generates `./qe-tests/TC_POST_users_iter1_20260415.json`
3. Python executes all test cases against the live API
4. On any failure → Bedrock regenerates only the failed cases (up to 3 retries)
5. HTML report saved to `./qe-reports/report_POST_users_iter{N}_{TIMESTAMP}.html`

---

### Generate test cases only

```
Generate test cases for DELETE /products/{id} at https://api.example.com
  auth: Bearer TOKEN
  format: ./standards/test_format.json
  policy: ./standards/qe_policy.md
```

Output: `./qe-tests/TC_DELETE_products_id_iter1_{DATE}.json`

---

### Execute an existing test file

```
Execute test file ./qe-tests/TC_POST_users_iter1_20260415.json
```

---

### Generate report from last run

```
Show report for the last /users test
```

---

## Test case file format

Generated files follow your `test_format.json` schema. Structure example:

```json
{
  "suite_id": "TC_POST_users_20260415",
  "suite_name": "Test Suite: POST /users",
  "generated_at": "2026-04-15T14:30:00",
  "iteration": 1,
  "dab_summary": "New user registration endpoint that accepts name and email...",
  "endpoint": {
    "base_url": "https://api.example.com",
    "path": "/users",
    "method": "POST",
    "common_headers": {
      "Content-Type": "application/json",
      "Authorization": "Bearer TOKEN"
    }
  },
  "test_cases": [
    {
      "id": "TC001",
      "name": "Happy path - valid payload",
      "category": "positive",
      "payload": { "name": "Alice", "email": "alice@test.com" },
      "headers_override": {},
      "expected": {
        "status_code": 201,
        "body_contains_keys": ["id", "name", "email"]
      }
    },
    {
      "id": "TC002",
      "name": "Missing required field - name",
      "category": "negative",
      "payload": { "email": "alice@test.com" },
      "headers_override": {},
      "expected": { "status_code": 400 }
    },
    {
      "id": "TC003",
      "name": "Unauthorized - no auth token",
      "category": "auth",
      "payload": { "name": "Alice", "email": "alice@test.com" },
      "headers_override": { "Authorization": null },
      "expected": { "status_code": 401 }
    },
    {
      "id": "TC004",
      "name": "Invalid type - name as integer",
      "category": "negative",
      "payload": { "name": 12345, "email": "alice@test.com" },
      "headers_override": {},
      "expected": { "status_code": 400 }
    },
    {
      "id": "TC005",
      "name": "Duplicate creation",
      "category": "negative",
      "payload": { "name": "Alice", "email": "alice@test.com" },
      "headers_override": {},
      "expected": { "status_code": 409 }
    }
  ]
}
```

> Setting `headers_override` key to `null` removes that header from the request (used for auth failure tests).

---

## HTML report

Every run produces a plan-aligned HTML page at `./qe-reports/report_*.html`:

| Section | Content |
|---|---|
| Header | Endpoint, iteration number, timestamp |
| DAB Summary | Feature context from the Bedrock analysis step |
| Test Plan | All planned scenarios with category, risk level, and coverage status (passed / failed / not run) |
| Execution Summary | Total / passed / failed / errors + overall pass rate bar |
| Results by Category | Per-category pass rate bar (positive, negative, auth, boundary, …) |
| Expected vs Actual | One row per test case, linked to its plan item — green (PASS) / red (FAIL) / yellow (ERROR) |
| Failure Detail | Plan item reference, failure reason, actual response body for every failed case |

---

## Retry loop (Step 6)

When execution fails, Bedrock receives the failed test cases together with their actual API responses and decides for each:

| Failure cause | Bedrock action |
|---|---|
| Wrong expected value in the test | Fixes the `expected` block to match actual API behaviour |
| Wrong payload or headers | Fixes the `payload` or `headers_override` |
| Real API bug | Keeps the expected value unchanged — test is correct, API is wrong |

Regenerated cases are merged with passed cases and re-executed. Repeats up to **3 iterations** (configurable via `max_retries`).

---

## Deployment (Docker)

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY mcp-server/ ./mcp-server/
COPY skills-md/  ./skills-md/
COPY standards/  ./standards/

CMD ["python3", "mcp-server/dso_qe_server.py"]
```

Inject environment variables at runtime via ECS task definition, Kubernetes secret, or equivalent.

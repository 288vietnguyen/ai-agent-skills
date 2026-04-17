# DSO QE Skill

Automated API test generation and execution for new feature changes (DAB). Provide an endpoint — the skill generates JSON test cases via AI, executes them via Python HTTP, retries failed cases, and produces an HTML report.

---

## How it works

```
User (endpoint info + format + policy)
        │
        ▼
┌──────────────────┐
│  qe-core-agent   │  ← thin router
└────────┬─────────┘
         │
         ▼
┌──────────────────────────────────────────────────────────┐
│  run-test-cycle                                          │
│                                                          │
│  Step 1-2  Analyze DAB + create test plan   (Bedrock)   │
│  Step 3    Generate .json test cases        (Bedrock)   │
│  Step 4    Execute HTTP requests            (Python)    │  ← no AI tokens
│  Step 5    Generate HTML report             (Python)    │  ← no AI tokens
│  Step 6    Regenerate failed cases          (Bedrock)   │
│            └─ loop back to Step 4 (max 3 retries)       │
└──────────────────────────────────────────────────────────┘
```

**AI (Bedrock) is used only in Steps 1-3 and 6.**
Steps 4 and 5 use zero AI tokens — pure Python HTTP execution and HTML rendering.

---

## Agents

| Agent | Role |
|---|---|
| `qe-core-agent` | Entry point. Parses intent, routes to the right subagent. |
| `run-test-cycle` | Full 6-step workflow with retry loop. Primary agent. |
| `generate-test-cases` | Step 3 only — generates a `.json` test case file from DAB info. |
| `execute-api-tests` | Step 4 only — executes an existing `.json` file, no AI. |
| `qe-test-report` | Step 5 only — generates an HTML report from saved results. |

---

## MCP Tools

| Tool | Step | AI? | Description |
|---|---|---|---|
| `qe_analyze_and_plan` | 1-2 | ✅ | Summarize DAB context and create test plan |
| `qe_generate_test_cases` | 3, 6 | ✅ | Generate JSON test cases from your format + policy |
| `qe_save_json_file` | 3 | ❌ | Save generated JSON to `./qe-tests/` |
| `qe_execute_tests` | 4 | ❌ | Python HTTP execution — read JSON, run requests, compare |
| `qe_save_results` | 4 | ❌ | Save execution results to `./qe-results/` |
| `qe_generate_html_report` | 5 | ❌ | Render HTML report to `./qe-reports/` |

---

## File Structure

```
DSO-AI/
├── mcp-server/
│   └── dso_qe_server.py          # MCP server — all QE tools
│
├── skills-md/qe-skills/
│   ├── README.md                  # this file
│   ├── qe-core-agent/
│   │   └── SKILL.md
│   ├── run-test-cycle/
│   │   └── SKILL.md
│   ├── generate-test-cases/
│   │   └── SKILL.md
│   ├── execute-api-tests/
│   │   └── SKILL.md
│   └── qe-test-report/
│       └── SKILL.md
│
├── standards/                     # YOU provide these
│   ├── test_format.json           # JSON schema for test cases
│   └── qe_policy.md               # Testing policy and rules
│
├── qe-tests/                      # Generated test case files (auto-created)
│   └── TC_{NAME}_iter{N}_{DATE}.json
│
├── qe-results/                    # Execution results (auto-created)
│   └── results_{NAME}_iter{N}_{TIMESTAMP}.json
│
└── qe-reports/                    # HTML reports (auto-created)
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
# Required — AWS for Bedrock
export AWS_REGION="ap-southeast-1"
export AWS_ACCESS_KEY_ID="..."
export AWS_SECRET_ACCESS_KEY="..."

# Optional overrides
export BEDROCK_MODEL_ID="us.anthropic.claude-opus-4-6-20250514"
export QE_REQUEST_TIMEOUT="30"       # HTTP timeout per test case (seconds)
export QE_TESTS_DIR="./qe-tests"
export QE_RESULTS_DIR="./qe-results"
export QE_REPORTS_DIR="./qe-reports"
```

### 3. Provide your standards files

You must supply two files before running the skill:

**`standards/test_format.json`** — defines the JSON schema that all generated test cases must follow.

**`standards/qe_policy.md`** — defines testing rules: required scenario categories, naming conventions, assertion standards.

The skill reads these files at runtime and passes them to Bedrock as part of the prompt.

### 4. Start the MCP server

```bash
python3 mcp-server/dso_qe_server.py
```

---

## Usage

### Full test cycle (most common)

```
Test POST /users at https://api.example.com
  with payload {"name": "Alice", "email": "alice@test.com"}
  and header Authorization: Bearer TOKEN
  format: ./standards/test_format.json
  policy: ./standards/qe_policy.md
```

The agent will:
1. Analyze the endpoint and create a test plan
2. Generate `./qe-tests/TC_POST_users_iter1_20260415.json`
3. Execute all test cases against the live API
4. If failures → regenerate the failed cases (up to 3 retries)
5. Output `./qe-reports/report_POST_users_iter{N}_{TIMESTAMP}.html`

---

### Generate test cases only (no execution)

```
Generate test cases for DELETE /products/{id} at https://api.example.com
  auth Bearer TOKEN
  format: ./standards/test_format.json
  policy: ./standards/qe_policy.md
```

Outputs: `./qe-tests/TC_DELETE_products_id_iter1_{DATE}.json`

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

## Generated test case file format

The structure of `./qe-tests/TC_*.json` follows your `test_format.json` schema. Example:

```json
{
  "suite_id": "TC_POST_users_20260415",
  "suite_name": "Test Suite: POST /users",
  "generated_at": "2026-04-15T14:30:00",
  "iteration": 1,
  "dab_summary": "New user registration endpoint...",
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
    }
  ]
}
```

> `headers_override` with `null` value removes that header from the request.

---

## HTML report

Each run produces a colour-coded HTML report at `./qe-reports/report_*.html`:

- **Header** — endpoint, iteration number, timestamp
- **DAB Summary** — feature context from the analysis step
- **Summary cards** — total / passed / failed / errors + pass rate bar
- **Expected vs Actual table** — one row per test case, green/red colour-coded
- **Failure Detail** — actual response body and failure reason for every failed case

---

## Retry loop

When Step 4 has failures, Step 6 sends the failed test cases (with actual API responses) back to Bedrock. Bedrock determines whether each failure is:

- **A bad test assertion** → fixes the `expected` block
- **A bad payload/headers** → fixes the test case inputs
- **A real API bug** → keeps the expected value (test is correct, API is wrong)

The regenerated cases are merged with the passed cases and re-executed. This repeats up to **3 iterations** (configurable via `max_retries`).

---

## Deployment (Docker)

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY mcp-server/ ./mcp-server/
COPY skills-md/ ./skills-md/
COPY standards/ ./standards/
CMD ["python3", "mcp-server/dso_qe_server.py"]
```

Environment variables should be injected at runtime via your container orchestration (ECS task definition, Kubernetes secret, etc.).

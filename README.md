# DSO AI Agent Skills

AI-powered automation skills for DevSecOps workflows. Each skill is a multi-agent system — a thin router delegates to subagents that call an MCP server, keeping execution logic in Python scripts and AI usage minimal and targeted.

---

## Architecture

```
User (plain text)
      │
      ▼
┌─────────────┐
│ Core Agent  │  ← thin router (parses intent, routes)
└──────┬──────┘
       │
       ▼
┌─────────────┐     ┌─────────────────┐
│  Subagent   │────▶│   MCP Server    │────▶ Python scripts / Bedrock / APIs
└─────────────┘     └─────────────────┘
```

Each skill follows the same pattern:
- **Core agent** — parses natural language, classifies intent, routes to one subagent
- **Subagents** — each owns one workflow phase, calls MCP tools to execute it
- **MCP server** — exposes Python functions as tools; handles all side effects (API calls, file I/O, AI)

---

## Skills

### Terraform Skill

Automates Terraform Enterprise workflows via plain language requests.

| Subagent | What it does |
|---|---|
| `core-agent` | Router — parses intent, routes to the right subagent |
| `plan-terraform-workspace` | Creates a speculative or standard plan run |
| `apply-terraform-run` | Applies a planned run |
| `init-terraform-code` | Generates Terraform code via Bedrock, pushes to SCM |
| `terraform-report` | Generates a PDF test report |

**MCP server:** `mcp-server/dso_terraform_server.py`

**Example requests:**
```
Create S3 bucket with versioning in workspace aws-demo-resource in dev
Plan workspace aws-demo-resource in staging
Apply the latest plan for workspace aws-demo-resource in dev
Generate report for workspace aws-demo-resource in nonprod
```

---

### QE Skill

Automated API test generation and execution for new feature changes (DAB).
AI generates JSON test cases; Python executes them — minimizing token usage.

| Subagent | What it does |
|---|---|
| `qe-core-agent` | Router — parses intent, routes to the right subagent |
| `run-test-cycle` | Full 6-step cycle: analyze → generate → execute → report (with retry) |
| `generate-test-cases` | Generates a `.json` test file from DAB info via Bedrock |
| `execute-api-tests` | Executes an existing `.json` test file via Python HTTP (no AI) |
| `qe-test-report` | Generates an HTML report from saved results (no AI) |

**MCP server:** `mcp-server/dso_qe_server.py`

**QE test cycle:**
```
Step 1-2  Analyze DAB + create test plan    (Bedrock)
Step 3    Generate .json test cases         (Bedrock)  ← uses your format + policy files
Step 4    Execute HTTP requests             (Python)   ← zero AI tokens
Step 5    Generate HTML report             (Python)   ← zero AI tokens
Step 6    Regenerate failed cases          (Bedrock)  ← retry loop, max 3 iterations
```

**Example requests:**
```
Test POST /users at https://api.example.com with payload {"name":"Alice"} auth Bearer TOKEN
Generate test cases for GET /products/{id} at https://shop.example.com
Execute test file ./qe-tests/TC_POST_users_iter1_20260415.json
Show report for the last /users test
```

> See [`skills-md/qe-skills/README.md`](skills-md/qe-skills/README.md) for full QE setup and usage.

---

## Repository Structure

```
DSO-AI/
├── mcp-server/
│   ├── dso_terraform_server.py     # Terraform MCP tools
│   └── dso_qe_server.py            # QE MCP tools
│
├── skills-md/
│   ├── terraform-skills/
│   │   ├── core-agent/SKILL.md
│   │   ├── plan-terraform-workspace/SKILL.md
│   │   ├── apply-terraform-run/SKILL.md
│   │   ├── init-terraform-code/SKILL.md
│   │   └── terraform-report/SKILL.md
│   │
│   └── qe-skills/
│       ├── README.md
│       ├── qe-core-agent/SKILL.md
│       ├── run-test-cycle/SKILL.md
│       ├── generate-test-cases/SKILL.md
│       ├── execute-api-tests/SKILL.md
│       └── qe-test-report/SKILL.md
│
├── standards/                      # User-provided (QE skill)
│   ├── test_format.json            # JSON schema for test cases
│   └── qe_policy.md                # Testing policy and rules
│
├── qe-tests/                       # Generated test case files (auto-created)
├── qe-results/                     # Execution results (auto-created)
├── qe-reports/                     # HTML reports (auto-created)
│
└── requirements.txt
```

---

## Setup

### Dependencies

```bash
pip install -r requirements.txt
```

### Environment variables

**Terraform skill:**
```bash
export TFE_URL="https://app.terraform.io"
export TFE_TOKEN="your-tfe-token"
export AWS_REGION="ap-southeast-1"
export STANDARDS_BUCKET="your-s3-bucket"
```

**QE skill:**
```bash
export AWS_REGION="ap-southeast-1"
export AWS_ACCESS_KEY_ID="..."
export AWS_SECRET_ACCESS_KEY="..."
export BEDROCK_MODEL_ID="us.anthropic.claude-opus-4-6-20250514"  # optional
export QE_REQUEST_TIMEOUT="30"                                    # optional
```

### Start MCP servers

```bash
# Terraform
python3 mcp-server/dso_terraform_server.py

# QE
python3 mcp-server/dso_qe_server.py
```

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
# Start the skill you need:
CMD ["python3", "mcp-server/dso_qe_server.py"]
```

Inject environment variables at runtime via your container orchestration (ECS task definition, Kubernetes secret, etc.).

---

## Design principles

- **Thin routers.** Core agents never call tools directly — they only parse, route, and relay.
- **One intent → one subagent.** No chaining between subagents.
- **AI where it adds value.** Bedrock is used for generation and analysis only — mechanical steps (HTTP execution, file I/O, report rendering) run as plain Python.
- **User-defined standards.** Format schemas and policy files are provided by the user, not hardcoded — the AI conforms to your standards.
- **Structured inputs, not raw text.** Core agents compact natural language into structured parameters before delegating.

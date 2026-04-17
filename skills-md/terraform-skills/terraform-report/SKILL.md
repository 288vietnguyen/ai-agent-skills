---
name: terraform-report
description: Generate TFE Test Plan and Test Report PDFs from Terraform Enterprise run data. Collects workspace run details (rollout/rollback), resource changes, and produces two formatted PDFs following the standard TFE templates.
compatibility: Requires the dso-terraform MCP server. Requires network access to Terraform Enterprise.
metadata:
  author: dso-ai
  version: "2.0"
---

# Terraform Report

## When to use this skill
Use this skill when a user wants to generate TFE Test Plan and Test Report PDFs. The skill produces **two PDF files** from the same input data:
1. **TFE Test Plan** — scope of testing, preparation, test approach with use cases, timeline
2. **TFE Test Report** — test execution summary, results, rollout/rollback details

## Required Inputs

### Environment Variables
Set these before running (consumed by the MCP server):
```bash
export TFE_URL="https://app.terraform.io"     # Terraform Enterprise base URL
export TFE_TOKEN="your-user-or-team-token"     # API token
```

### Request Inputs (from user)
| Input | Description |
|---|---|
| Request ID | ITSM request ID (e.g., "CHG0012345") |
| Request Change | Change request description (e.g., "Create S3 bucket with versioning") |
| TFE run for Rollout | Run ID(s) for rollout (e.g., "run-abc123") |
| TFE run for Rollback | Run ID(s) for rollback (e.g., "run-def456") |

## MCP Tools

All steps are executed via the **dso-terraform** MCP server. The subagent calls these tools sequentially:

| Step | MCP Tool | Description |
|------|----------|-------------|
| 1 | `report_collect_data` | Fetch run details and resource changes from TFE API |
| 2 | `report_generate_pdf` | Generate Test Plan and Test Report PDFs |

### Tool Arguments

**Step 1 — report_collect_data:**

| Argument | Required | Description |
|---|---|---|
| `action_change` | Yes | Change request description |
| `itsm_id` | Yes | ITSM request ID |
| `aws_account_name` | Yes | AWS account name |
| `aws_account_id` | Yes | AWS account ID |
| `environment` | Yes | Environment name (e.g., nonprod, prod) |
| `detail_workload` | Yes | Detail of workload for this request |
| `workspace_name` | Yes | TFE workspace name |
| `rollout_run_id` | Yes | TFE run ID for rollout |
| `rollback_run_id` | Yes | TFE run ID for rollback |
| `day_start` | No | Testing start date (default: today) |
| `day_end` | No | Testing end date (default: today) |
| `output` | No | Output JSON file path (default: report_data.json) |

**Step 2 — report_generate_pdf:**

| Argument | Required | Description |
|---|---|---|
| `input_file` | Yes | Input JSON file from Step 1 |
| `output_plan` | No | Output Test Plan PDF path (default: TFE_Test_Plan.pdf) |
| `output_report` | No | Output Test Report PDF path (default: TFE_Test_Report.pdf) |

## Flow

### Step 1: Collect Report Data
Fetch run details and resource changes from TFE API for the workspace.

**MCP tool call:**
```
report_collect_data(
    action_change="Create S3 bucket with versioning",
    itsm_id="CHG0012345",
    aws_account_name="aws-demo-account",
    aws_account_id="123456789012",
    environment="nonprod",
    detail_workload="Deploy S3 bucket for data storage",
    workspace_name="ws-demo-nonprod",
    rollout_run_id="run-abc123",
    rollback_run_id="run-def456",
    output="report_data.json"
)
```

**What it does:**
- Fetches run details from TFE API (`GET /api/v2/runs/{run_id}`)
- Fetches plan JSON output (`GET /api/v2/plans/{plan_id}/json-output`)
- Extracts resource changes (created/changed/deleted) per workspace
- Extracts resource attributes for Test Plan use cases
- Derives test objectives (e.g., "Create New S3 Bucket", "Update Ec2 Instance")
- Determines overall test result (Accepted if all rollout runs succeeded)
- Saves consolidated data as JSON

**exit_code 0** = success, **exit_code 1** = failure.

---

### Step 2: Generate PDFs
Generate both TFE Test Plan and Test Report PDFs from the collected data.

**MCP tool call:**
```
report_generate_pdf(
    input_file="report_data.json",
    output_plan="TFE_Test_Plan.pdf",
    output_report="TFE_Test_Report.pdf"
)
```

**What it does:**
- Reads the JSON data from Step 1
- Generates **two PDFs**:
  - **TFE Test Plan PDF** — cover page, scope, preparation, test approach table, timeline
  - **TFE Test Report PDF** — cover page, testing summary, test results with rollout/rollback

**exit_code 0** = success, **exit_code 1** = failure.

---

## Template Structures

### TFE Test Plan

**Page 1 — Cover Page**
- **Title:** TFE Test Plan
- **Request Description:** from `action_change`
- **ID:** ITSM - from `itsm_id`
- **Sign-off table:** STT | Unit | Sign (DevSecOps, IT PM/DL, SOS, IT QE)

**Page 2+ — Plan Content**
- **1. Scope of Testing** — List of resource changes (Create New, Update, Delete)
- **2. Test Preparation** — AWS Account ID, Environment, TFE Workspace name
- **3. Test Approach** — Table: STT (UC1, UC2...) | Test Objective | Objective Attributes | Actual Result
- **4. Timeline** — System Testing from/to dates

### TFE Test Report

**Page 1 — Cover Page**
- **Title:** TFE Test Report
- **Request Description:** from `action_change`
- **ID:** ITSM - from `itsm_id`
- **Sign-off table:** STT | Unit | Sign (DevSecOps, IT PM/DL, SOS, IT QE)

**Page 2 — Summary of Testing Process**
- **1.1** Testing execution time (System Testing dates)
- **1.2** Test Participants (DSO System User, OAT)
- **1.3** Environment and Testing Tool (AWS Account details, workload)
- **1.4** Purpose and scope (Testing deploy infrastructure by Terraform)

**Pages 3+ — Test Result**
- **2.1** General Test result (Accepted / Not Accepted)
- **2.2** Summary table (TFE workspace results, verified resources)
- **2.3** Infrastructure Testing
  - **A. TFE Rollout** — Per workspace: run URL, resource overview table
  - **B. TFE Rollback** — Per workspace: run URL, resource overview table

---

## Error Handling

| Scenario | Behavior |
|---|---|
| TFE API unreachable | Step 1 prints error and exits with exit_code 1 |
| Invalid run ID | Step 1 prints warning and continues with empty data |
| Missing input JSON | Step 2 exits with clear error message |
| Invalid JSON format | Step 2 exits with parsing error details |
| PDF generation fails | Step 2 exits with error details |

## API Reference
- [Terraform Cloud Runs API](https://developer.hashicorp.com/terraform/cloud-docs/api-docs/run)
- [Terraform Cloud Plans API](https://developer.hashicorp.com/terraform/cloud-docs/api-docs/plans)
- Get run: `GET /api/v2/runs/:run_id`
- Get plan JSON: `GET /api/v2/plans/:plan_id/json-output`

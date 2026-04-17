---
name: plan-terraform-workspace
description: Plan a Terraform workspace via the TFE REST API. Use when a Terraform workspace needs a new plan. Supports plan-only (speculative) and plan-and-apply types. Validates workspace lock state, creates a plan run, and returns results including all changed resources.
compatibility: Requires the dso-terraform MCP server. Requires network access to Terraform Enterprise.
metadata:
  author: dso-ai
  version: "2.0"
---

# Plan Terraform Workspace

## When to use this skill
Use this skill when you need to create a Terraform plan on a workspace. Supports two plan types:
- **plan-only** — speculative plan, cannot be applied afterward
- **plan-and-apply** — standard run that can be applied later

## Required Inputs

### Environment Variables
Set these before running (consumed by the MCP server):
```bash
export TFE_URL="https://app.terraform.io"     # Terraform Enterprise base URL
export TFE_TOKEN="your-user-or-team-token"     # API token (org tokens NOT supported)
```

### Tool Arguments
- `workspace_id` (required) - The Terraform workspace ID (e.g., `ws-CZcmD7eagjhyX0vN`)
- `plan_type` (required) - `plan-only` or `plan-and-apply`
- `tfe_url` (optional) - Overrides `TFE_URL` env var
- `token` (optional) - Overrides `TFE_TOKEN` env var

## MCP Tools

All steps are executed via the **dso-terraform** MCP server. The subagent calls these tools sequentially:

| Step | MCP Tool | Description |
|------|----------|-------------|
| 1 | `plan_validate_workspace` | Check workspace is not locked, last run is finished |
| 2 | `plan_create_run` | Create a plan run on the workspace |
| 3 | `plan_get_result` | Poll until plan completes, return resource changes |

## Flow

### Step 1: Validate Workspace
Confirm the workspace is not locked and the last run is finished.

**MCP tool call:**
```
plan_validate_workspace(workspace_id="$WORKSPACE_ID")
```

**Validates:**
- Workspace is **not locked** — if locked, aborts with lock owner details
- Last run is **not in progress** — if the last run is still planning, retries up to 3 times with a 5-minute wait between each retry

**exit_code 0** = pass, **exit_code 1** = fail (abort the skill).

---

### Step 2: Plan the Workspace
Create a new plan run on the workspace.

**MCP tool call:**
```
plan_create_run(workspace_id="$WORKSPACE_ID", plan_type="plan-and-apply")
```

Or for a speculative plan:
```
plan_create_run(workspace_id="$WORKSPACE_ID", plan_type="plan-only")
```

**Output:** JSON with `run_id` and `plan_type` for use in Step 3.

---

### Step 3: Get Plan Result
Poll the run status until the plan completes, then retrieve the result with all changed resources.

**MCP tool call:**
```
plan_get_result(run_id="$RUN_ID", poll_interval=10, timeout=600)
```

**Polls until status is one of:** `planned`, `planned_and_finished`, `errored`, `discarded`, `canceled`, `force_canceled`

**Output:** JSON summary including:
- Run status and plan type
- Resource additions, changes, and destructions counts
- List of all changed resources with address, type, name, provider, and actions

**exit_code 0** = plan completed successfully, **exit_code 1** = plan failed.

---

## Error Handling
| Scenario | Behavior |
|---|---|
| Workspace is locked | Step 1 aborts with lock owner details |
| Last run still planning | Step 1 retries 3 times (5 min intervals), then aborts |
| Invalid plan type | Step 2 rejects with argparse error |
| Plan times out | Step 3 exits after timeout (default 600s) |
| Network/auth errors | All tools exit with clear error messages |

## API Reference
- [Terraform Cloud Runs API](https://developer.hashicorp.com/terraform/cloud-docs/api-docs/run)
- [Terraform Cloud Plans API](https://developer.hashicorp.com/terraform/cloud-docs/api-docs/plans)
- Create run endpoint: `POST /api/v2/runs`
- Get run endpoint: `GET /api/v2/runs/:run_id`
- Get plan JSON: `GET /api/v2/plans/:plan_id/json-output`
- List workspace runs: `GET /api/v2/workspaces/:workspace_id/runs`

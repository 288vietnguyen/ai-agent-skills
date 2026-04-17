---
name: apply-terraform-run
description: Apply a Terraform run via the TFE REST API. Use when a Terraform run is in planned state and needs to be applied. Validates run state, confirms plan-and-apply type, triggers apply, and polls for the final result.
compatibility: Requires the dso-terraform MCP server. Requires network access to Terraform Enterprise.
metadata:
  author: dso-ai
  version: "2.0"
---

# Apply Terraform Run

## When to use this skill
Use this skill when a Terraform run exists in `planned` state and needs to be applied. The run must be a plan-and-apply type (not plan-only or destroy).

## Required Inputs

### Environment Variables
Set these before running (consumed by the MCP server):
```bash
export TFE_URL="https://app.terraform.io"     # Terraform Enterprise base URL
export TFE_TOKEN="your-user-or-team-token"     # API token (org tokens NOT supported)
```

### Tool Arguments
- `run_id` (required) - The Terraform run ID (e.g., `run-CZcmD7eagjhyX0vN`)
- `tfe_url` (optional) - Overrides `TFE_URL` env var
- `token` (optional) - Overrides `TFE_TOKEN` env var

## MCP Tools

All steps are executed via the **dso-terraform** MCP server. The subagent calls these tools sequentially:

| Step | MCP Tool | Description |
|------|----------|-------------|
| 1 | `apply_validate_run_state` | Confirm run is in 'planned' state with no errors |
| 2 | `apply_validate_plan_and_apply` | Confirm run is plan-and-apply type |
| 3 | `apply_run` | Trigger apply via TFE API |
| 4 | `apply_get_run_result` | Poll until terminal state, return results |

## Flow

### Step 1: Validate Run State
Confirm the run is in `planned` state with no errors.

**MCP tool call:**
```
apply_validate_run_state(run_id="$RUN_ID")
```

**Validates:**
- Run status is `planned` (not `errored`, `discarded`, etc.)
- No error messages present on the run

**exit_code 0** = pass, **exit_code 1** = fail (abort the skill).

---

### Step 2: Validate Plan and Apply
Confirm the run is a standard plan-and-apply operation (not plan-only or destroy).

**MCP tool call:**
```
apply_validate_plan_and_apply(run_id="$RUN_ID")
```

**Validates:**
- `plan-only` is `false`
- `is-destroy` is `false`

**exit_code 0** = pass, **exit_code 1** = fail (abort the skill).

---

### Step 3: Apply the Run
Send the apply action to the TFE REST API.

**MCP tool call:**
```
apply_run(run_id="$RUN_ID", comment="Applied via DSO AI agent")
```

**Expected response:** HTTP 202 (apply queued successfully).

---

### Step 4: Get Run Result
Poll the run status until it reaches a terminal state and report the outcome.

**MCP tool call:**
```
apply_get_run_result(run_id="$RUN_ID", poll_interval=10, timeout=600)
```

**Polls until status is one of:** `applied`, `errored`, `discarded`, `canceled`, `force_canceled`

**Output:** JSON summary with run status, resource additions/changes/destructions.

**exit_code 0** = `applied` successfully, **exit_code 1** = any other terminal state.

---

## Error Handling
| Scenario | Behavior |
|---|---|
| Run not in `planned` state | Step 1 fails with descriptive error |
| Run is plan-only or destroy | Step 2 fails with descriptive error |
| HTTP 409 on apply | Run was not paused for confirmation |
| Apply times out | Step 4 exits after timeout (default 600s) |
| Network/auth errors | All tools exit with clear error messages |

## API Reference
- [Terraform Cloud Runs API](https://developer.hashicorp.com/terraform/cloud-docs/api-docs/run)
- Apply endpoint: `POST /api/v2/runs/:run_id/actions/apply`
- Get run endpoint: `GET /api/v2/runs/:run_id`

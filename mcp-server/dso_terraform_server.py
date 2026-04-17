#!/usr/bin/env python3
"""
DSO Terraform MCP Server

Centralised MCP server that exposes all Terraform automation scripts as
MCP tools. Subagents connect to this server to execute scripts instead of
running them directly via the shell tool.

Architecture:
    Subagent ──MCP tool call──▶ MCP Server ──subprocess──▶ Python script
                                     │
                                     ▼
                              Returns stdout/stderr as tool result

Usage:
    python3 mcp-server/dso_terraform_server.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT_DIR / "skills-md" / "terraform-skills"

PLAN_SCRIPTS = SKILLS_DIR / "plan-terraform-workspace" / "scripts"
APPLY_SCRIPTS = SKILLS_DIR / "apply-terraform-run" / "scripts"
INIT_SCRIPTS = SKILLS_DIR / "init-terraform-code" / "scripts"
REPORT_SCRIPTS = SKILLS_DIR / "terraform-report" / "scripts"

# ---------------------------------------------------------------------------
# Server
# ---------------------------------------------------------------------------
mcp = FastMCP(
    "dso-terraform",
    description="DSO Terraform automation tools — plan, apply, init code, and report generation",
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _run_script(script_path: Path, args: list[str], cwd: Path | None = None) -> str:
    """Run a Python script as a subprocess and return combined output.

    Returns a JSON string with ``status``, ``stdout``, and ``stderr``.
    """
    cmd = [sys.executable, str(script_path)] + args
    env = {**os.environ}

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd=str(cwd) if cwd else str(script_path.parent),
        env=env,
        timeout=900,  # 15 min max
    )

    output = {
        "exit_code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }
    return json.dumps(output, indent=2)


def _build_args(**kwargs) -> list[str]:
    """Build CLI argument list from keyword arguments, skipping None/empty values."""
    args: list[str] = []
    for key, value in kwargs.items():
        if value is None or value == "":
            continue
        flag = f"--{key.replace('_', '-')}"
        if isinstance(value, bool):
            if value:
                args.append(flag)
        else:
            args.extend([flag, str(value)])
    return args


# ╔═════════════════════════════════════════════════════════════════════════╗
# ║  PLAN TERRAFORM WORKSPACE — 3 tools                                   ║
# ╚═════════════════════════════════════════════════════════════════════════╝

@mcp.tool()
def plan_validate_workspace(
    workspace_id: str,
    tfe_url: str | None = None,
    token: str | None = None,
) -> str:
    """Validate that a Terraform workspace is not locked and the last run is finished.

    Must pass before creating a plan run. Retries up to 3 times with 5-minute
    intervals if the last run is still in progress.

    Args:
        workspace_id: Terraform workspace ID (e.g., ws-CZcmD7eagjhyX0vN)
        tfe_url: TFE base URL (optional — falls back to TFE_URL env var)
        token: TFE API token (optional — falls back to TFE_TOKEN env var)
    """
    args = _build_args(workspace_id=workspace_id, tfe_url=tfe_url, token=token)
    return _run_script(PLAN_SCRIPTS / "validate_workspace.py", args)


@mcp.tool()
def plan_create_run(
    workspace_id: str,
    plan_type: str,
    message: str | None = None,
    tfe_url: str | None = None,
    token: str | None = None,
) -> str:
    """Create a Terraform plan run on a workspace via the TFE REST API.

    Args:
        workspace_id: Terraform workspace ID (e.g., ws-CZcmD7eagjhyX0vN)
        plan_type: Either "plan-only" (speculative) or "plan-and-apply" (standard)
        message: Optional message for the run
        tfe_url: TFE base URL (optional — falls back to TFE_URL env var)
        token: TFE API token (optional — falls back to TFE_TOKEN env var)
    """
    args = _build_args(
        workspace_id=workspace_id, plan_type=plan_type,
        message=message, tfe_url=tfe_url, token=token,
    )
    return _run_script(PLAN_SCRIPTS / "plan_workspace.py", args)


@mcp.tool()
def plan_get_result(
    run_id: str,
    poll_interval: int = 10,
    timeout: int = 600,
    tfe_url: str | None = None,
    token: str | None = None,
) -> str:
    """Poll a Terraform run until planning is complete and return the plan result.

    Returns JSON with run status, resource additions/changes/destructions, and
    a list of all changed resources.

    Args:
        run_id: Terraform run ID (e.g., run-CZcmD7eagjhyX0vN)
        poll_interval: Seconds between status checks (default: 10)
        timeout: Max seconds to wait for completion (default: 600)
        tfe_url: TFE base URL (optional — falls back to TFE_URL env var)
        token: TFE API token (optional — falls back to TFE_TOKEN env var)
    """
    args = _build_args(
        run_id=run_id, poll_interval=poll_interval,
        timeout=timeout, tfe_url=tfe_url, token=token,
    )
    return _run_script(PLAN_SCRIPTS / "get_plan_result.py", args)


# ╔═════════════════════════════════════════════════════════════════════════╗
# ║  APPLY TERRAFORM RUN — 4 tools                                        ║
# ╚═════════════════════════════════════════════════════════════════════════╝

@mcp.tool()
def apply_validate_run_state(
    run_id: str,
    tfe_url: str | None = None,
    token: str | None = None,
) -> str:
    """Validate that a Terraform run is in 'planned' state with no errors.

    Args:
        run_id: Terraform run ID (e.g., run-CZcmD7eagjhyX0vN)
        tfe_url: TFE base URL (optional — falls back to TFE_URL env var)
        token: TFE API token (optional — falls back to TFE_TOKEN env var)
    """
    args = _build_args(run_id=run_id, tfe_url=tfe_url, token=token)
    return _run_script(APPLY_SCRIPTS / "validate_run_state.py", args)


@mcp.tool()
def apply_validate_plan_and_apply(
    run_id: str,
    tfe_url: str | None = None,
    token: str | None = None,
) -> str:
    """Validate that a Terraform run is a plan-and-apply type (not plan-only or destroy).

    Args:
        run_id: Terraform run ID (e.g., run-CZcmD7eagjhyX0vN)
        tfe_url: TFE base URL (optional — falls back to TFE_URL env var)
        token: TFE API token (optional — falls back to TFE_TOKEN env var)
    """
    args = _build_args(run_id=run_id, tfe_url=tfe_url, token=token)
    return _run_script(APPLY_SCRIPTS / "validate_plan_and_apply.py", args)


@mcp.tool()
def apply_run(
    run_id: str,
    comment: str | None = None,
    tfe_url: str | None = None,
    token: str | None = None,
) -> str:
    """Trigger apply on a Terraform run via the TFE REST API.

    The run must be in 'planned' state. Sends POST to
    /api/v2/runs/{run_id}/actions/apply.

    Args:
        run_id: Terraform run ID (e.g., run-CZcmD7eagjhyX0vN)
        comment: Optional comment for the apply action
        tfe_url: TFE base URL (optional — falls back to TFE_URL env var)
        token: TFE API token (optional — falls back to TFE_TOKEN env var)
    """
    args = _build_args(run_id=run_id, comment=comment, tfe_url=tfe_url, token=token)
    return _run_script(APPLY_SCRIPTS / "apply_run.py", args)


@mcp.tool()
def apply_get_run_result(
    run_id: str,
    poll_interval: int = 10,
    timeout: int = 600,
    tfe_url: str | None = None,
    token: str | None = None,
) -> str:
    """Poll a Terraform run after apply until it reaches a terminal state.

    Returns JSON with run status and resource additions/changes/destructions.

    Args:
        run_id: Terraform run ID (e.g., run-CZcmD7eagjhyX0vN)
        poll_interval: Seconds between status checks (default: 10)
        timeout: Max seconds to wait for completion (default: 600)
        tfe_url: TFE base URL (optional — falls back to TFE_URL env var)
        token: TFE API token (optional — falls back to TFE_TOKEN env var)
    """
    args = _build_args(
        run_id=run_id, poll_interval=poll_interval,
        timeout=timeout, tfe_url=tfe_url, token=token,
    )
    return _run_script(APPLY_SCRIPTS / "get_run_result.py", args)


# ╔═════════════════════════════════════════════════════════════════════════╗
# ║  INIT TERRAFORM CODE — 6 tools                                        ║
# ╚═════════════════════════════════════════════════════════════════════════╝

@mcp.tool()
def init_check_memory(
    change_request: str,
    region: str | None = None,
) -> str:
    """Check MemoryDB for similar past executions (Step 0).

    Runs BEFORE all other init steps. Returns JSON with cache_hit boolean.
    On cache hit, skip Steps 1-3 and pass cached_context to init_generate_code.

    Args:
        change_request: Description of the change request
        region: AWS region (optional — falls back to AWS_REGION env var)
    """
    args = _build_args(change_request=change_request, region=region)
    return _run_script(INIT_SCRIPTS / "check_memory.py", args, cwd=INIT_SCRIPTS)


@mcp.tool()
def init_validate_clean_state(
    plan_result: str,
) -> str:
    """Validate the workspace has 0 resource changes (no drift) (Step 1).

    Uses the JSON output from the plan-terraform-workspace skill.

    Args:
        plan_result: JSON string — output from plan_get_result tool
    """
    args = _build_args(plan_result=plan_result)
    return _run_script(INIT_SCRIPTS / "validate_clean_state.py", args)


@mcp.tool()
def init_clone_workspace_repo(
    workspace_id: str,
    clone_dir: str = "./workspace-repo",
    tfe_url: str | None = None,
    token: str | None = None,
) -> str:
    """Clone the workspace VCS repository (Step 2).

    Fetches VCS config from the TFE workspace and clones via git.

    Args:
        workspace_id: Terraform workspace ID (e.g., ws-CZcmD7eagjhyX0vN)
        clone_dir: Directory to clone the repository into (default: ./workspace-repo)
        tfe_url: TFE base URL (optional — falls back to TFE_URL env var)
        token: TFE API token (optional — falls back to TFE_TOKEN env var)
    """
    args = _build_args(
        workspace_id=workspace_id, clone_dir=clone_dir,
        tfe_url=tfe_url, token=token,
    )
    return _run_script(INIT_SCRIPTS / "clone_workspace_repo.py", args)


@mcp.tool()
def init_fetch_standards(
    bucket: str,
    output_dir: str = "./standards",
    prefix: str | None = None,
    files: str | None = None,
    region: str | None = None,
) -> str:
    """Download Terraform coding standards from an S3 bucket (Step 3).

    Args:
        bucket: S3 bucket name containing standards
        output_dir: Local directory to download standards to (default: ./standards)
        prefix: S3 key prefix (optional — falls back to STANDARDS_PREFIX env var)
        files: Space-separated list of .md files (optional — falls back to STANDARDS_FILES env var)
        region: AWS region (optional — falls back to AWS_REGION env var)
    """
    cmd_args = _build_args(
        bucket=bucket, output_dir=output_dir,
        prefix=prefix, region=region,
    )
    # --files takes multiple positional-like values
    if files:
        cmd_args.extend(["--files"] + files.split())
    return _run_script(INIT_SCRIPTS / "fetch_standards.py", cmd_args)


@mcp.tool()
def init_generate_code(
    change_request: str,
    standards_dir: str,
    output_dir: str,
    workspace_dir: str = "",
    assets_dir: str | None = None,
    region: str | None = None,
    model_id: str | None = None,
    workspace_id: str = "",
    workspace_name: str = "",
    vcs_repo_url: str = "",
    vcs_branch: str = "",
    cached_context: str | None = None,
) -> str:
    """Generate Terraform code via Amazon Bedrock — Claude Opus 4.6 (Step 4).

    Two modes:
    - CREATE: change request contains creation keywords + resource type → includes templates
    - MODIFY: no new resource → uses existing code context only

    Args:
        change_request: Description of the change request to implement
        standards_dir: Directory containing fetched standards .md files
        output_dir: Directory to write generated Terraform files
        workspace_dir: Directory with existing workspace Terraform code (optional)
        assets_dir: Override assets/terraform-template path (optional)
        region: AWS region for Bedrock (optional — falls back to AWS_REGION)
        model_id: Bedrock model ID override (optional — falls back to BEDROCK_MODEL_ID)
        workspace_id: Workspace ID stored in memory (optional)
        workspace_name: Workspace name stored in memory (optional)
        vcs_repo_url: VCS repository URL stored in memory (optional)
        vcs_branch: VCS branch stored in memory (optional)
        cached_context: JSON from init_check_memory cached_context — skips internal memory lookup (optional)
    """
    args = _build_args(
        change_request=change_request,
        standards_dir=standards_dir,
        workspace_dir=workspace_dir,
        output_dir=output_dir,
        assets_dir=assets_dir,
        region=region,
        model_id=model_id,
        workspace_id=workspace_id,
        workspace_name=workspace_name,
        vcs_repo_url=vcs_repo_url,
        vcs_branch=vcs_branch,
        cached_context=cached_context,
    )
    return _run_script(INIT_SCRIPTS / "generate_terraform_code.py", args, cwd=INIT_SCRIPTS)


@mcp.tool()
def init_push_to_scm(
    repo_dir: str,
    source_dir: str,
    branch: str,
    target_branch: str,
    working_dir: str = "",
    commit_message: str = "Init Terraform code via DSO AI agent",
) -> str:
    """Push generated Terraform code to SCM and create a merge request (Step 5).

    Copies generated files into the cloned repo, creates a feature/ branch,
    commits, pushes, and auto-creates a GitLab merge request.

    Args:
        repo_dir: Path to the cloned workspace repository
        source_dir: Path to directory with generated Terraform files
        branch: Branch name — must start with 'feature/'
        target_branch: Target branch for merge request (e.g., main)
        working_dir: Subdirectory in the repo for Terraform code (default: root)
        commit_message: Git commit message
    """
    args = _build_args(
        repo_dir=repo_dir,
        source_dir=source_dir,
        working_dir=working_dir,
        branch=branch,
        target_branch=target_branch,
        commit_message=commit_message,
    )
    return _run_script(INIT_SCRIPTS / "push_to_scm.py", args)


# ╔═════════════════════════════════════════════════════════════════════════╗
# ║  TERRAFORM REPORT — 2 tools                                           ║
# ╚═════════════════════════════════════════════════════════════════════════╝

@mcp.tool()
def report_collect_data(
    action_change: str,
    itsm_id: str,
    aws_account_name: str,
    aws_account_id: str,
    environment: str,
    detail_workload: str,
    workspace_name: str,
    rollout_run_id: str,
    rollback_run_id: str,
    day_start: str | None = None,
    day_end: str | None = None,
    output: str = "report_data.json",
    tfe_url: str | None = None,
    token: str | None = None,
) -> str:
    """Collect TFE run data for report generation (Step 1).

    Fetches run details and resource changes for rollout and rollback runs.

    Args:
        action_change: Change request description
        itsm_id: ITSM request ID (e.g., CHG0012345)
        aws_account_name: AWS account name
        aws_account_id: AWS account ID
        environment: Environment name (e.g., nonprod, prod)
        detail_workload: Detail of workload for this request
        workspace_name: TFE workspace name
        rollout_run_id: TFE run ID for rollout
        rollback_run_id: TFE run ID for rollback
        day_start: Testing start date (default: today)
        day_end: Testing end date (default: today)
        output: Output JSON file path (default: report_data.json)
        tfe_url: TFE base URL (optional — falls back to TFE_URL env var)
        token: TFE API token (optional — falls back to TFE_TOKEN env var)
    """
    args = _build_args(
        action_change=action_change,
        itsm_id=itsm_id,
        aws_account_name=aws_account_name,
        aws_account_id=aws_account_id,
        environment=environment,
        detail_workload=detail_workload,
        workspace_name=workspace_name,
        rollout_run_id=rollout_run_id,
        rollback_run_id=rollback_run_id,
        day_start=day_start,
        day_end=day_end,
        output=output,
        tfe_url=tfe_url,
        token=token,
    )
    return _run_script(REPORT_SCRIPTS / "collect_report_data.py", args)


@mcp.tool()
def report_generate_pdf(
    input_file: str,
    output_plan: str = "TFE_Test_Plan.pdf",
    output_report: str = "TFE_Test_Report.pdf",
) -> str:
    """Generate TFE Test Plan and Test Report PDFs (Step 2).

    Reads JSON from report_collect_data and produces two PDFs.

    Args:
        input_file: Path to the JSON data file from report_collect_data
        output_plan: Output Test Plan PDF path (default: TFE_Test_Plan.pdf)
        output_report: Output Test Report PDF path (default: TFE_Test_Report.pdf)
    """
    args = ["--input", input_file, "--output-plan", output_plan, "--output-report", output_report]
    return _run_script(REPORT_SCRIPTS / "generate_report_pdf.py", args)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    mcp.run()

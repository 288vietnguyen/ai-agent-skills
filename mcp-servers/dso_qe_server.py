#!/usr/bin/env python3
"""
DSO QE MCP Server

Exposes API quality-engineering automation as MCP tools.

Flow:
    Step 1    Collect DAB info
    Step 2    qe_analyze_and_plan      — Bedrock: DAB summary + structured test plan (plan items with IDs)
    Step 3    qe_generate_test_cases   — Bedrock: generate JSON test cases mapped to plan items
              qe_save_json_file        — Save generated JSON to disk
    Step 4    qe_execute_tests         — Python HTTP: read JSON, run requests, compare (NO AI)
              qe_save_results          — Save results + embedded test plan to disk
    Step 5    qe_generate_html_report  — Python template: plan-aligned HTML report (NO AI)
    Retry     qe_generate_test_cases   — Bedrock: regenerate failed cases (back to Step 4)

AI (Bedrock) is used ONLY in Steps 2, 3, and retry.
Steps 4 and 5 use zero AI tokens.

The test plan is the backbone — test cases are generated from it and the report maps
results back to each plan item with category-level coverage breakdown.

Usage:
    python3 mcp-server/dso_qe_server.py
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

import boto3
import requests as http_requests
from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_TESTS_DIR = ROOT_DIR / "qe-tests"
DEFAULT_RESULTS_DIR = ROOT_DIR / "qe-results"
DEFAULT_REPORTS_DIR = ROOT_DIR / "qe-reports"

AWS_REGION = os.environ.get("AWS_REGION", "ap-southeast-1")
BEDROCK_MODEL_ID = os.environ.get(
    "BEDROCK_MODEL_ID", "us.anthropic.claude-opus-4-6-20250514"
)
REQUEST_TIMEOUT = int(os.environ.get("QE_REQUEST_TIMEOUT", "30"))

# ---------------------------------------------------------------------------
# Server
# ---------------------------------------------------------------------------
mcp = FastMCP(
    "dso-qe",
    description="DSO QE automation — analyze, generate JSON test cases, execute via Python, HTML report",
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ok(data: dict) -> str:
    return json.dumps({"exit_code": 0, **data}, indent=2)


def _err(message: str) -> str:
    return json.dumps({"exit_code": 1, "error": message}, indent=2)


def _safe_json(value: str | None) -> dict | list | None:
    if not value:
        return None
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return None


def _read_file(path: str) -> str:
    """Read a file and return its content, or raise with a clear message."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {path}")
    return p.read_text(encoding="utf-8")


def _call_bedrock(prompt: str) -> str:
    client = boto3.client("bedrock-runtime", region_name=AWS_REGION)
    body = json.dumps({
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 8192,
        "messages": [{"role": "user", "content": prompt}],
    })
    response = client.invoke_model(modelId=BEDROCK_MODEL_ID, body=body)
    result = json.loads(response["body"].read())
    return result["content"][0]["text"]


def _test_name_from_endpoint(method: str, endpoint: str) -> str:
    name = re.sub(r"[{}]", "", endpoint)
    name = re.sub(r"[^a-zA-Z0-9_/]", "_", name)
    name = name.strip("/").replace("/", "_")
    return f"{method.upper()}_{name}" if name else f"{method.upper()}_api"


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _datestamp() -> str:
    return datetime.now().strftime("%Y%m%d")


# ╔═════════════════════════════════════════════════════════════════════════╗
# ║  STEP 1-2 — qe_analyze_and_plan  (Bedrock)                            ║
# ╚═════════════════════════════════════════════════════════════════════════╝

@mcp.tool()
def qe_analyze_and_plan(
    base_url: str,
    endpoint: str,
    method: str,
    headers: str | None = None,
    payload: str | None = None,
) -> str:
    """Analyze API feature (DAB) information and produce a test plan using Amazon Bedrock.

    Step 1-2 of the QE cycle. Uses AI to summarize the feature context and plan
    which test scenario categories are needed. Output feeds into qe_generate_test_cases.

    Args:
        base_url: API base URL (e.g., https://api.example.com)
        endpoint: Endpoint path (e.g., /users or /products/{id})
        method: HTTP method — GET POST PUT PATCH DELETE
        headers: JSON string of request headers (optional)
        payload: JSON string of request body for POST/PUT/PATCH (optional)
    """
    try:
        headers_dict = _safe_json(headers) or {}
        payload_dict = _safe_json(payload)

        prompt = f"""You are a senior QA engineer analyzing a new API feature (DAB change).

## Feature Information
- Base URL: {base_url}
- Endpoint: {endpoint}
- Method: {method}
- Request Headers: {json.dumps(headers_dict, indent=2)}
- Request Payload: {json.dumps(payload_dict, indent=2) if payload_dict else "none"}

## Your tasks:

1. Write a concise **DAB summary** (2-4 sentences) describing what this endpoint does,
   what data it accepts, and what the expected behaviour is.

2. Create a **test plan** with individual scenario items. Each item must have:
   - A unique ID (P001, P002, ...)
   - A category: positive | negative | auth | boundary | not-found | duplicate
   - A short scenario description (what input, what expected result)
   - A risk level: high | medium | low
   Think thoroughly — cover happy path, every required field missing, auth failure,
   type mismatches, boundary values, and any domain-specific edge cases.

3. Suggest a **test_name** identifier (e.g., POST_users, GET_products_id).

Return a JSON object with exactly these fields:
{{
  "dab_summary": "...",
  "test_name": "...",
  "test_plan": [
    {{
      "id": "P001",
      "category": "positive",
      "scenario": "Valid payload returns 201 with created resource",
      "risk": "high"
    }},
    {{
      "id": "P002",
      "category": "negative",
      "scenario": "Missing required field X returns 400",
      "risk": "high"
    }}
  ]
}}

Return ONLY the JSON object. No markdown, no explanation."""

        raw = _call_bedrock(prompt)

        # Strip any accidental markdown fences
        raw = re.sub(r"^```(?:json)?\n?", "", raw.strip())
        raw = re.sub(r"\n?```$", "", raw.strip())

        result = json.loads(raw)

        return _ok({
            "dab_summary": result.get("dab_summary", ""),
            "test_plan": result.get("test_plan", []),
            "test_name": result.get("test_name", _test_name_from_endpoint(method, endpoint)),
        })

    except FileNotFoundError as exc:
        return _err(str(exc))
    except json.JSONDecodeError as exc:
        return _err(f"Bedrock returned invalid JSON: {exc}")
    except Exception as exc:
        return _err(f"qe_analyze_and_plan failed: {exc}")


# ╔═════════════════════════════════════════════════════════════════════════╗
# ║  STEP 3 / STEP 6 — qe_generate_test_cases  (Bedrock)                  ║
# ╚═════════════════════════════════════════════════════════════════════════╝

@mcp.tool()
def qe_generate_test_cases(
    dab_summary: str,
    base_url: str,
    endpoint: str,
    method: str,
    format_file: str,
    policy_file: str,
    headers: str | None = None,
    payload: str | None = None,
    test_plan: str | None = None,
    test_name: str | None = None,
    iteration: int = 1,
    failed_cases: str | None = None,
) -> str:
    """Generate a JSON test case file using Amazon Bedrock.

    Reads the user-provided format_file (JSON schema) and policy_file (testing standards).
    When test_plan is provided, generates one test case per plan item and adds a plan_ref
    field to each test case linking it back to the plan item ID.

    For retry runs (Step 6): pass failed_cases to regenerate only those cases.
    Passed cases are preserved and merged into the output automatically.

    Args:
        dab_summary: Plain text summary of the feature from qe_analyze_and_plan
        base_url: API base URL
        endpoint: Endpoint path
        method: HTTP method
        format_file: Path to user-provided JSON format file (defines test case schema)
        policy_file: Path to user-provided policy standard file (testing rules)
        headers: JSON string of request headers (optional)
        payload: JSON string of request body (optional)
        test_plan: JSON string of plan items from qe_analyze_and_plan (optional but recommended)
        test_name: Name identifier; derived from endpoint+method if omitted
        iteration: Current iteration number (1 = first run, 2+ = retry)
        failed_cases: JSON string of failed test cases from qe_execute_tests (for retry only)
    """
    try:
        format_content = _read_file(format_file)
        policy_content = _read_file(policy_file)

        headers_dict = _safe_json(headers) or {}
        payload_dict = _safe_json(payload)
        plan_list = _safe_json(test_plan) or []
        failed_list = _safe_json(failed_cases) or []
        resolved_name = test_name or _test_name_from_endpoint(method, endpoint)

        is_retry = iteration > 1 and bool(failed_list)
        plan_section = (
            f"\n## Test Plan\nGenerate one test case per plan item below. "
            f"Set the `plan_ref` field on each test case to the plan item ID.\n"
            f"{json.dumps(plan_list, indent=2)}\n"
        ) if plan_list else ""

        if is_retry:
            prompt = f"""You are a senior QA engineer reviewing failed API test cases and fixing them.

## Feature Summary
{dab_summary}

## Endpoint
- Base URL: {base_url}
- Endpoint: {endpoint}
- Method: {method}
- Headers: {json.dumps(headers_dict, indent=2)}
- Payload: {json.dumps(payload_dict, indent=2) if payload_dict else "none"}

## Your JSON Format Standard
{format_content}

## Your Policy Standard
{policy_content}

## Failed Test Cases (Iteration {iteration - 1})
Each entry includes the actual API response received. Review and fix:
{json.dumps(failed_list, indent=2)}

## Instructions
For each failed test case, decide:
  a. Wrong expected value → fix the `expected` block to match correct API behaviour
  b. Wrong payload or headers → fix `payload` or `headers_override`
  c. Real API bug → keep expected as-is (test is correct, API is wrong)

Return ONLY the fixed test cases as a JSON array using the same IDs and plan_ref values.
Strictly follow the format schema. No markdown, no explanation.
"""
        else:
            prompt = f"""You are a senior QA engineer generating API test cases.

## Feature Summary
{dab_summary}

## Endpoint
- Base URL: {base_url}
- Endpoint: {endpoint}
- Method: {method}
- Headers: {json.dumps(headers_dict, indent=2)}
- Payload: {json.dumps(payload_dict, indent=2) if payload_dict else "none"}

## Your JSON Format Standard
The test case file MUST conform exactly to this format:
{format_content}

## Your Policy Standard
{policy_content}
{plan_section}
## Instructions
1. Generate a complete test suite following the format, policy, and plan above.
2. Each test case must have a `plan_ref` field set to the plan item ID it covers.
3. Use realistic payloads and expectations based on the endpoint information.
4. For path parameters like {{id}}, use a placeholder like "test-id-123" or 1.
5. Return ONLY the complete JSON test suite object. No markdown, no explanation.
"""

        raw = _call_bedrock(prompt)
        raw = re.sub(r"^```(?:json)?\n?", "", raw.strip())
        raw = re.sub(r"\n?```$", "", raw.strip())

        generated = json.loads(raw)

        # For retry: merge fixed cases back with passed cases
        # (caller passes only failed_cases; we return only regenerated cases for merging)
        if is_retry:
            # generated is a list of fixed test cases
            test_cases = generated if isinstance(generated, list) else generated.get("test_cases", [])
            return _ok({
                "test_cases": test_cases,
                "test_name": resolved_name,
                "iteration": iteration,
                "mode": "retry",
                "regenerated_count": len(test_cases),
            })
        else:
            # generated is the full suite object
            test_cases = generated.get("test_cases", [])
            return _ok({
                "test_suite": generated,
                "test_cases": test_cases,
                "test_name": resolved_name,
                "iteration": iteration,
                "mode": "initial",
                "test_count": len(test_cases),
            })

    except FileNotFoundError as exc:
        return _err(str(exc))
    except json.JSONDecodeError as exc:
        return _err(f"Bedrock returned invalid JSON: {exc}")
    except Exception as exc:
        return _err(f"qe_generate_test_cases failed: {exc}")


# ╔═════════════════════════════════════════════════════════════════════════╗
# ║  STEP 3 — qe_save_json_file                                            ║
# ╚═════════════════════════════════════════════════════════════════════════╝

@mcp.tool()
def qe_save_json_file(
    content: str,
    test_name: str,
    iteration: int = 1,
    output_dir: str | None = None,
) -> str:
    """Save generated test case JSON content to a file on disk.

    Args:
        content: JSON string of the full test suite
        test_name: Name identifier used to build the filename
        iteration: Iteration number (appended to filename)
        output_dir: Directory to save the file (default: ./qe-tests)
    """
    try:
        out_dir = Path(output_dir) if output_dir else DEFAULT_TESTS_DIR
        out_dir.mkdir(parents=True, exist_ok=True)

        filename = f"TC_{test_name}_iter{iteration}_{_datestamp()}.json"
        file_path = out_dir / filename

        # Validate it's valid JSON before saving
        parsed = json.loads(content)
        file_path.write_text(json.dumps(parsed, indent=2), encoding="utf-8")

        test_cases = parsed.get("test_cases", [])

        return _ok({
            "file_path": str(file_path),
            "filename": filename,
            "test_count": len(test_cases),
            "test_case_ids": [tc.get("id") for tc in test_cases],
        })

    except json.JSONDecodeError as exc:
        return _err(f"Invalid JSON content: {exc}")
    except Exception as exc:
        return _err(f"qe_save_json_file failed: {exc}")


# ╔═════════════════════════════════════════════════════════════════════════╗
# ║  STEP 4 — qe_execute_tests  (Python HTTP — NO AI)                     ║
# ╚═════════════════════════════════════════════════════════════════════════╝

def _check_response(actual_body: dict | None, expected: dict) -> tuple[bool, str]:
    """Check actual response body against expected assertions. Returns (passed, reason)."""
    if not expected:
        return True, ""

    # body_contains_keys
    required_keys = expected.get("body_contains_keys", [])
    if required_keys and isinstance(actual_body, dict):
        missing = [k for k in required_keys if k not in actual_body]
        if missing:
            return False, f"Missing keys in body: {missing}"

    # body_match
    body_match = expected.get("body_match", {})
    if body_match and isinstance(actual_body, dict):
        mismatches = []
        for key, expected_val in body_match.items():
            actual_val = actual_body.get(key)
            if actual_val != expected_val:
                mismatches.append(f"{key}: expected={expected_val!r}, actual={actual_val!r}")
        if mismatches:
            return False, f"Body mismatch: {'; '.join(mismatches)}"

    return True, ""


@mcp.tool()
def qe_execute_tests(
    test_file_path: str,
    base_url_override: str | None = None,
    headers_override: str | None = None,
) -> str:
    """Execute a JSON test case file against a live API using Python HTTP requests.

    Reads the JSON file, runs each test case, compares actual vs expected.
    NO AI model used — zero token cost.

    Args:
        test_file_path: Path to the JSON test case file
        base_url_override: Override the base_url from the JSON file (optional)
        headers_override: JSON string to override/add to common headers (optional)
    """
    try:
        file_path = Path(test_file_path)
        if not file_path.exists():
            return _err(f"Test file not found: {test_file_path}")

        suite = json.loads(file_path.read_text(encoding="utf-8"))

        endpoint_info = suite.get("endpoint", {})
        base_url = base_url_override or endpoint_info.get("base_url", "")
        ep_path = endpoint_info.get("path", "")
        method = endpoint_info.get("method", "GET").upper()
        common_headers = dict(endpoint_info.get("common_headers", {}))

        # Apply headers_override on top of common headers
        extra_headers = _safe_json(headers_override) or {}
        common_headers.update(extra_headers)

        test_cases = suite.get("test_cases", [])
        results = []

        for tc in test_cases:
            tc_id = tc.get("id", "?")
            tc_name = tc.get("name", "")
            tc_headers_override = tc.get("headers_override", {}) or {}
            tc_payload = tc.get("payload")
            expected = tc.get("expected", {})
            expected_status = expected.get("status_code", 200)

            # Build headers: common + per-test override (null = remove header)
            headers = dict(common_headers)
            for k, v in tc_headers_override.items():
                if v is None:
                    headers.pop(k, None)
                else:
                    headers[k] = v

            url = f"{base_url.rstrip('/')}{ep_path}"

            try:
                resp = http_requests.request(
                    method=method,
                    url=url,
                    json=tc_payload if tc_payload is not None else None,
                    headers=headers,
                    timeout=REQUEST_TIMEOUT,
                )
                actual_status = resp.status_code
                try:
                    actual_body = resp.json()
                except Exception:
                    actual_body = None
                actual_body_str = resp.text[:1000]

                # Status check
                status_ok = actual_status == expected_status
                body_ok, body_reason = _check_response(actual_body, expected)

                if status_ok and body_ok:
                    status = "PASS"
                    failure_reason = None
                else:
                    status = "FAIL"
                    reasons = []
                    if not status_ok:
                        reasons.append(f"Expected status {expected_status}, got {actual_status}")
                    if not body_ok:
                        reasons.append(body_reason)
                    failure_reason = " | ".join(reasons)

            except http_requests.exceptions.ConnectionError:
                status = "ERROR"
                actual_status = None
                actual_body_str = ""
                failure_reason = f"Connection error: could not reach {url}"
            except http_requests.exceptions.Timeout:
                status = "ERROR"
                actual_status = None
                actual_body_str = ""
                failure_reason = f"Request timed out after {REQUEST_TIMEOUT}s"

            results.append({
                "id": tc_id,
                "name": tc_name,
                "status": status,
                "expected_status": expected_status,
                "actual_status": actual_status,
                "actual_body": actual_body_str,
                "failure_reason": failure_reason,
            })

        passed = sum(1 for r in results if r["status"] == "PASS")
        failed = sum(1 for r in results if r["status"] == "FAIL")
        errors = sum(1 for r in results if r["status"] == "ERROR")

        return _ok({
            "test_file": test_file_path,
            "total": len(results),
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "results": results,
        })

    except json.JSONDecodeError as exc:
        return _err(f"Invalid JSON in test file: {exc}")
    except Exception as exc:
        return _err(f"qe_execute_tests failed: {exc}")


# ╔═════════════════════════════════════════════════════════════════════════╗
# ║  STEP 4 — qe_save_results                                              ║
# ╚═════════════════════════════════════════════════════════════════════════╝

@mcp.tool()
def qe_save_results(
    test_results: str,
    test_name: str,
    endpoint_info: str | None = None,
    test_plan: str | None = None,
    dab_summary: str | None = None,
    iteration: int = 1,
    output_dir: str | None = None,
) -> str:
    """Persist test execution results to a JSON file for later reporting.

    Embeds the test plan and DAB summary into the results file so the HTML
    report can render a plan-aligned view without needing them passed separately.

    Args:
        test_results: JSON string of results from qe_execute_tests
        test_name: Name identifier for the results file
        endpoint_info: JSON string with endpoint metadata (optional)
        test_plan: JSON string of plan items from qe_analyze_and_plan (optional)
        dab_summary: Plain text DAB summary (optional)
        iteration: Current iteration number
        output_dir: Directory to save results (default: ./qe-results)
    """
    try:
        out_dir = Path(output_dir) if output_dir else DEFAULT_RESULTS_DIR
        out_dir.mkdir(parents=True, exist_ok=True)

        results_dict = _safe_json(test_results) or {}
        endpoint_dict = _safe_json(endpoint_info) or {}
        plan_list = _safe_json(test_plan) or []

        filename = f"results_{test_name}_iter{iteration}_{_timestamp()}.json"
        file_path = out_dir / filename

        data = {
            "test_name": test_name,
            "iteration": iteration,
            "timestamp": datetime.now().isoformat(),
            "dab_summary": dab_summary or "",
            "test_plan": plan_list,
            "endpoint": endpoint_dict,
            "results": results_dict,
        }
        file_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

        return _ok({
            "results_file_path": str(file_path),
            "filename": filename,
        })

    except Exception as exc:
        return _err(f"qe_save_results failed: {exc}")


# ╔═════════════════════════════════════════════════════════════════════════╗
# ║  STEP 5 — qe_generate_html_report  (NO AI)                            ║
# ╚═════════════════════════════════════════════════════════════════════════╝

def _badge(status: str) -> str:
    icons = {"PASS": "✅", "FAIL": "❌", "ERROR": "⚠️"}
    colors = {
        "PASS": "background:#c6f6d5;color:#276749",
        "FAIL": "background:#fed7d7;color:#9b2c2c",
        "ERROR": "background:#fefcbf;color:#7b341e",
    }
    return (
        f'<span style="display:inline-block;padding:2px 10px;border-radius:12px;'
        f'font-size:12px;font-weight:600;{colors.get(status,"")}">'
        f'{icons.get(status,"")} {status}</span>'
    )


def _bar(pct: int, color: str = "#38a169") -> str:
    empty = 100 - pct
    return (
        f'<div style="display:flex;align-items:center;gap:8px">'
        f'<div style="flex:1;background:#e2e8f0;border-radius:6px;height:8px;overflow:hidden">'
        f'<div style="width:{pct}%;height:100%;background:{color};border-radius:6px"></div>'
        f'</div>'
        f'<span style="font-size:13px;font-weight:600;color:#4a5568;min-width:38px">{pct}%</span>'
        f'</div>'
    )


def _risk_badge(risk: str) -> str:
    colors = {"high": "#fed7d7;color:#9b2c2c", "medium": "#fefcbf;color:#7b341e", "low": "#e2e8f0;color:#4a5568"}
    style = colors.get(risk.lower(), "#e2e8f0;color:#4a5568")
    return f'<span style="background:{style};padding:1px 7px;border-radius:10px;font-size:11px;font-weight:600">{risk}</span>'


def _render_html(
    results_data: dict,
    endpoint_info: dict,
    test_plan: list,
    dab_summary: str,
    test_name: str,
    iteration: int,
) -> str:
    result_list = results_data.get("results", [])
    total = results_data.get("total", len(result_list))
    passed = results_data.get("passed", 0)
    failed = results_data.get("failed", 0)
    errors = results_data.get("errors", 0)
    pass_pct = round(passed / total * 100) if total > 0 else 0

    method = endpoint_info.get("method", "").upper()
    base_url = endpoint_info.get("base_url", "")
    ep_path = endpoint_info.get("path", endpoint_info.get("endpoint", ""))
    full_endpoint = f"{base_url}{ep_path}"
    test_file = results_data.get("test_file", "N/A")
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Build result lookup by plan_ref and by id
    result_by_plan: dict[str, dict] = {}
    result_by_id: dict[str, dict] = {}
    for r in result_list:
        result_by_id[r.get("id", "")] = r
        plan_ref = r.get("plan_ref", "")
        if plan_ref:
            result_by_plan[plan_ref] = r

    # ── Section: DAB Summary ────────────────────────────────────────────────
    dab_section = f"""
    <div class="section">
      <h2>DAB Summary</h2>
      <div class="dab-box">{dab_summary or "No summary provided."}</div>
    </div>"""

    # ── Section: Test Plan ──────────────────────────────────────────────────
    plan_rows = []
    for item in test_plan:
        pid = item.get("id", "")
        result = result_by_plan.get(pid)
        if result:
            covered = _badge(result.get("status", ""))
        else:
            covered = '<span style="color:#a0aec0;font-size:13px">— not run</span>'
        plan_rows.append(
            f'<tr>'
            f'<td style="font-weight:600;color:#3182ce">{pid}</td>'
            f'<td><span style="background:#e2e8f0;color:#4a5568;padding:1px 7px;border-radius:10px;font-size:11px;font-weight:600">{item.get("category","")}</span></td>'
            f'<td>{item.get("scenario","")}</td>'
            f'<td>{_risk_badge(item.get("risk",""))}</td>'
            f'<td>{covered}</td>'
            f'</tr>'
        )

    plan_section = ""
    if test_plan:
        plan_section = f"""
    <div class="section">
      <h2>Test Plan</h2>
      <table>
        <thead>
          <tr>
            <th style="width:60px">ID</th>
            <th style="width:100px">Category</th>
            <th>Scenario</th>
            <th style="width:80px">Risk</th>
            <th style="width:110px">Result</th>
          </tr>
        </thead>
        <tbody>{"".join(plan_rows)}</tbody>
      </table>
    </div>"""

    # ── Section: Execution Summary ──────────────────────────────────────────
    summary_section = f"""
    <div class="section">
      <h2>Execution Summary</h2>
      <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:20px">
        <div class="stat-card stat-total"><div class="value">{total}</div><div class="label">Total</div></div>
        <div class="stat-card stat-pass"><div class="value">{passed}</div><div class="label">Passed</div></div>
        <div class="stat-card stat-fail"><div class="value">{failed}</div><div class="label">Failed</div></div>
        <div class="stat-card stat-error"><div class="value">{errors}</div><div class="label">Errors</div></div>
      </div>
      {_bar(pass_pct)}
    </div>"""

    # ── Section: Results by Category ───────────────────────────────────────
    category_stats: dict[str, dict] = {}
    for item in test_plan:
        cat = item.get("category", "other")
        if cat not in category_stats:
            category_stats[cat] = {"total": 0, "passed": 0}
        category_stats[cat]["total"] += 1
        pid = item.get("id", "")
        r = result_by_plan.get(pid)
        if r and r.get("status") == "PASS":
            category_stats[cat]["passed"] += 1

    cat_rows = []
    for cat, stats in category_stats.items():
        cat_total = stats["total"]
        cat_passed = stats["passed"]
        cat_pct = round(cat_passed / cat_total * 100) if cat_total > 0 else 0
        color = "#38a169" if cat_pct == 100 else "#e53e3e" if cat_pct == 0 else "#d69e2e"
        cat_rows.append(
            f'<tr>'
            f'<td><span style="background:#e2e8f0;color:#4a5568;padding:2px 10px;border-radius:10px;font-size:12px;font-weight:600">{cat}</span></td>'
            f'<td style="text-align:center">{cat_passed}/{cat_total}</td>'
            f'<td style="min-width:200px">{_bar(cat_pct, color)}</td>'
            f'</tr>'
        )

    category_section = ""
    if cat_rows:
        category_section = f"""
    <div class="section">
      <h2>Results by Category</h2>
      <table>
        <thead><tr><th style="width:130px">Category</th><th style="width:90px;text-align:center">Pass/Total</th><th>Pass Rate</th></tr></thead>
        <tbody>{"".join(cat_rows)}</tbody>
      </table>
    </div>"""

    # ── Section: Expected vs Actual ─────────────────────────────────────────
    plan_id_map = {item.get("id"): item for item in test_plan}
    table_rows = []
    for r in result_list:
        status = r.get("status", "")
        plan_ref = r.get("plan_ref", "—")
        plan_item = plan_id_map.get(plan_ref, {})
        row_bg = {"PASS": "#f0fff4", "FAIL": "#fff5f5", "ERROR": "#fffbf0"}.get(status, "")
        table_rows.append(
            f'<tr style="background:{row_bg}">'
            f'<td style="font-weight:600;color:#3182ce">{plan_ref}</td>'
            f'<td style="color:#4a5568">{r.get("id","")}</td>'
            f'<td>{r.get("name","")}</td>'
            f'<td style="text-align:center">{r.get("expected_status","")}</td>'
            f'<td style="text-align:center">{r.get("actual_status") or "—"}</td>'
            f'<td>{_badge(status)}</td>'
            f'</tr>'
        )

    results_section = f"""
    <div class="section">
      <h2>Expected vs Actual</h2>
      <table>
        <thead>
          <tr>
            <th style="width:65px">Plan</th>
            <th style="width:65px">TC</th>
            <th>Scenario</th>
            <th style="width:90px">Expected</th>
            <th style="width:90px">Actual</th>
            <th style="width:110px">Result</th>
          </tr>
        </thead>
        <tbody>{"".join(table_rows)}</tbody>
      </table>
    </div>"""

    # ── Section: Failure Detail ─────────────────────────────────────────────
    failures = [r for r in result_list if r.get("status") in ("FAIL", "ERROR")]
    if failures:
        fail_blocks = []
        for r in failures:
            body = (r.get("actual_body", "") or "").replace("<", "&lt;").replace(">", "&gt;")
            plan_ref = r.get("plan_ref", "")
            plan_item = plan_id_map.get(plan_ref, {})
            plan_hint = f" — Plan: {plan_item.get('scenario','')}" if plan_item else ""
            fail_blocks.append(
                f'<div style="background:#fff5f5;border:1px solid #fed7d7;border-radius:8px;padding:14px 18px;margin-bottom:12px">'
                f'<div style="font-size:14px;font-weight:600;color:#c53030;margin-bottom:8px">'
                f'{r.get("id","")} ({plan_ref}){plan_hint}</div>'
                f'<div style="font-size:13px;color:#4a5568;margin:4px 0"><strong>Reason:</strong> {r.get("failure_reason","")}</div>'
                f'<div style="font-size:13px;color:#4a5568;margin:4px 0"><strong>Actual body:</strong> '
                f'<code style="background:#f7fafc;padding:2px 6px;border-radius:4px;font-family:monospace;font-size:12px">{body[:600]}</code></div>'
                f'</div>'
            )
        failures_section = (
            '<div class="section"><h2>Failure Detail</h2>'
            + "".join(fail_blocks) + "</div>"
        )
    else:
        failures_section = (
            '<div class="section"><h2>Failure Detail</h2>'
            '<div class="dab-box" style="border-left-color:#38a169;color:#276749">'
            'All test cases passed. No failures to report.</div></div>'
        )

    # ── Assemble full HTML ──────────────────────────────────────────────────
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>QE Test Report — {method} {full_endpoint}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: #f5f7fa; color: #1a1a2e; }}
  .container {{ max-width: 1100px; margin: 32px auto; padding: 0 24px; }}
  .header {{ background: #1a1a2e; color: #fff; padding: 28px 32px; border-radius: 12px 12px 0 0; }}
  .header h1 {{ font-size: 22px; font-weight: 600; }}
  .header .meta {{ font-size: 13px; color: #a0aec0; margin-top: 6px; }}
  .body {{ background: #fff; border-radius: 0 0 12px 12px; padding: 28px 32px; box-shadow: 0 4px 20px rgba(0,0,0,0.08); }}
  .section {{ margin-bottom: 32px; }}
  .section h2 {{ font-size: 15px; font-weight: 600; color: #4a5568; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 14px; border-bottom: 2px solid #e2e8f0; padding-bottom: 8px; }}
  .dab-box {{ background: #f7fafc; border-left: 4px solid #667eea; padding: 14px 18px; border-radius: 0 8px 8px 0; font-size: 14px; line-height: 1.6; color: #2d3748; }}
  .stat-card {{ background: #f7fafc; border-radius: 10px; padding: 18px 20px; text-align: center; border: 1px solid #e2e8f0; }}
  .stat-card .value {{ font-size: 32px; font-weight: 700; }}
  .stat-card .label {{ font-size: 12px; color: #718096; margin-top: 4px; text-transform: uppercase; letter-spacing: 0.5px; }}
  .stat-pass .value {{ color: #38a169; }}
  .stat-fail .value {{ color: #e53e3e; }}
  .stat-error .value {{ color: #d69e2e; }}
  .stat-total .value {{ color: #3182ce; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  th {{ background: #f7fafc; color: #4a5568; font-weight: 600; text-align: left; padding: 10px 14px; border-bottom: 2px solid #e2e8f0; }}
  td {{ padding: 10px 14px; border-bottom: 1px solid #f0f0f0; vertical-align: middle; }}
  tr:last-child td {{ border-bottom: none; }}
  .footer {{ text-align: center; font-size: 12px; color: #a0aec0; margin-top: 24px; padding-bottom: 32px; }}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <h1>{method} {full_endpoint}
      <span style="background:#4a5568;color:#e2e8f0;padding:2px 10px;border-radius:12px;font-size:13px;font-weight:600;margin-left:8px">Iteration {iteration}</span>
    </h1>
    <div class="meta">Generated: {generated_at} &nbsp;|&nbsp; File: {test_file}</div>
  </div>
  <div class="body">
    {dab_section}
    {plan_section}
    {summary_section}
    {category_section}
    {results_section}
    {failures_section}
  </div>
  <div class="footer">DSO QE Agent &mdash; {generated_at}</div>
</div>
</body>
</html>"""


@mcp.tool()
def qe_generate_html_report(
    test_results: str,
    test_name: str,
    endpoint_info: str | None = None,
    test_plan: str | None = None,
    dab_summary: str | None = None,
    iteration: int = 1,
    output_dir: str | None = None,
) -> str:
    """Generate a plan-aligned HTML test report from test execution results.

    The report is structured around the original test plan — showing DAB summary,
    planned scenarios with coverage status, category-level pass rates, and an
    expected vs actual table that links each result back to its plan item.

    NO AI model used — pure Python rendering.

    Args:
        test_results: JSON string of results from qe_execute_tests
        test_name: Name identifier for the report file
        endpoint_info: JSON string with endpoint metadata (base_url, path, method)
        test_plan: JSON string of plan items from qe_analyze_and_plan (recommended)
        dab_summary: Plain text DAB summary from qe_analyze_and_plan (recommended)
        iteration: Iteration number shown in the report header
        output_dir: Directory to save the HTML file (default: ./qe-reports)
    """
    try:
        out_dir = Path(output_dir) if output_dir else DEFAULT_REPORTS_DIR
        out_dir.mkdir(parents=True, exist_ok=True)

        results_data = _safe_json(test_results) or {}
        endpoint_dict = _safe_json(endpoint_info) or {}
        plan_list = _safe_json(test_plan) or []
        summary_text = dab_summary or endpoint_dict.get("dab_summary", "")

        # If called from qe_test_report standalone, read plan/summary from results file
        if not plan_list and "test_plan" in results_data:
            plan_list = results_data.get("test_plan", [])
        if not summary_text and "dab_summary" in results_data:
            summary_text = results_data.get("dab_summary", "")

        html_content = _render_html(
            results_data, endpoint_dict, plan_list, summary_text, test_name, iteration
        )

        filename = f"report_{test_name}_iter{iteration}_{_timestamp()}.html"
        report_path = out_dir / filename
        report_path.write_text(html_content, encoding="utf-8")

        result_list = results_data.get("results", [])
        total = results_data.get("total", len(result_list))
        passed = results_data.get("passed", 0)
        failed = results_data.get("failed", 0)

        return _ok({
            "report_path": str(report_path),
            "filename": filename,
            "summary": {
                "total": total,
                "passed": passed,
                "failed": failed,
                "pass_rate": f"{round(passed/total*100)}%" if total > 0 else "N/A",
            },
        })

    except Exception as exc:
        return _err(f"qe_generate_html_report failed: {exc}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    mcp.run()

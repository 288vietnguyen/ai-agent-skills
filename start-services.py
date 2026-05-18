#!/usr/bin/env python3
"""Start all DSO-AI backend services locally with uvicorn.

Usage:
  python3 start-services.py           # start all
  python3 start-services.py auth sup  # start specific services by alias
  python3 start-services.py --stop    # kill all tracked pids
"""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent
ENV_FILE = ROOT / ".env"

INFRA_CONTAINERS = [

]

SERVICES = [
    {
        "name": "auth-service",
        "alias": "auth",
        "dir": ROOT / "services/auth-service",
        "app": "app.main:app",
        "port": 8001,
    },
    {
        "name": "supervisor-service",
        "alias": "sup",
        "dir": ROOT / "services/supervisor-service",
        "app": "app.main:app",
        "port": 8002,
    },
    {
        "name": "general-services",
        "alias": "gen",
        "dir": ROOT / "services/general-services",
        "app": "app.main:app",
        "port": 8003,
    },
    {
        "name": "user-control-service",
        "alias": "user",
        "dir": ROOT / "services/user-control-service",
        "app": "app.main:app",
        "port": 8004,
    },
    {
        "name": "mcp-service",
        "alias": "mcp",
        "dir": ROOT / "services/mcp-service",
        "app": "app.main:app",
        "port": 8005,
    },
    {
        "name": "vault-mcp-server",
        "alias": "dso-vault-mcp",
        "dir": ROOT / "mcp-servers/vault-mcp-server",
        "app": "app.main:app",
        "port": 8090,
    }
]

PID_FILE = ROOT / ".services.pids"
LOG_DIR = ROOT / "logs"


def _venv_python(svc_dir: Path) -> str:
    for candidate in ["venv/bin/python3", "venv/bin/python", ".venv/bin/python3"]:
        p = svc_dir / candidate
        if p.exists():
            return str(p)
    return sys.executable


def _venv_uvicorn(svc_dir: Path) -> str:
    for candidate in ["venv/bin/uvicorn", ".venv/bin/uvicorn"]:
        p = svc_dir / candidate
        if p.exists():
            return str(p)
    return "uvicorn"


def _install_deps(svc_dir: Path) -> None:
    req = svc_dir / "requirements.txt"
    if not req.exists():
        return
    python = _venv_python(svc_dir)
    print(f"[DEPS] {svc_dir.name} — installing requirements...")
    result = subprocess.run(
        [python, "-m", "pip", "install", "-r", str(req), "-q"],
        cwd=str(svc_dir),
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(f"[DEPS] FAILED:\n{result.stderr.strip()[-400:]}")
    else:
        print(f"[DEPS] {svc_dir.name} — ok")


def _container_status(name: str) -> str:
    """Return container status string or empty string if not found."""
    r = subprocess.run(
        ["podman", "inspect", name, "--format", "{{.State.Status}}|{{.State.Health.Status}}"],
        capture_output=True, text=True,
    )
    return r.stdout.strip() if r.returncode == 0 else ""


def _wait_healthy(name: str, timeout: int = 60) -> bool:
    """Wait until container is running and healthy (or running if no healthcheck)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        status = _container_status(name)
        if not status:
            time.sleep(1)
            continue
        state, _, health = status.partition("|")
        if state == "running":
            if health in ("", "healthy"):
                return True
            if health == "unhealthy":
                return False
        time.sleep(1)
    return False


def _ensure_infra() -> None:
    """Start all podman compose infra and wait for every container to be healthy."""
    print("[INFRA] Starting podman compose (all services)...")
    proc = subprocess.run(
        ["podman", "compose", "up", "-d"],
        cwd=str(ROOT),
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        print(f"[INFRA] podman compose up FAILED:\n{proc.stderr.strip()[-400:]}")
        sys.exit(1)

    print("[INFRA] Waiting for containers to be healthy...")
    all_ok = True
    for c in INFRA_CONTAINERS:
        sys.stdout.write(f"[INFRA] {c['name']:20s} waiting...")
        sys.stdout.flush()
        ok = _wait_healthy(c["name"], timeout=90)
        if ok:
            print(" ready")
        else:
            print(" TIMEOUT/UNHEALTHY")
            all_ok = False

    if not all_ok:
        print("[INFRA] Some containers failed — services may not start correctly.")
    else:
        print("[INFRA] All infra ready.")


def _kill_port(port: int) -> None:
    """Kill any process listening on the given port."""
    try:
        result = subprocess.run(
            ["lsof", "-ti", f"tcp:{port}"],
            capture_output=True, text=True,
        )
        pids_on_port = result.stdout.strip().split()
        for pid_str in pids_on_port:
            if not pid_str:
                continue
            try:
                pid = int(pid_str)
                os.kill(pid, signal.SIGTERM)
                time.sleep(0.3)
                # SIGKILL if still alive
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                print(f"         killed pid={pid} on port={port}")
            except (ProcessLookupError, ValueError):
                pass
    except FileNotFoundError:
        # lsof not available — try fuser
        try:
            subprocess.run(["fuser", "-k", f"{port}/tcp"], capture_output=True)
        except FileNotFoundError:
            pass


def start(filter_aliases: list[str] | None = None) -> None:
    LOG_DIR.mkdir(exist_ok=True)
    _ensure_infra()
    pids: dict[str, int] = {}

    targets = SERVICES
    if filter_aliases:
        targets = [s for s in SERVICES if s["alias"] in filter_aliases or s["name"] in filter_aliases]
        if not targets:
            print(f"No matching services for: {filter_aliases}")
            sys.exit(1)

    for svc in targets:
        svc_dir: Path = svc["dir"]
        if not svc_dir.exists():
            print(f"[SKIP] {svc['name']} — directory not found: {svc_dir}")
            continue

        _install_deps(svc_dir)
        print(f"[PORT] clearing port {svc['port']} ...")
        _kill_port(svc["port"])

        log_path = LOG_DIR / f"{svc['name']}.log"
        uvicorn_bin = _venv_uvicorn(svc_dir)

        cmd = [
            uvicorn_bin,
            svc["app"],
            "--host", "0.0.0.0",
            "--port", str(svc["port"]),
            "--reload",
            "--log-level", "info",
        ]

        env = os.environ.copy()
        if ENV_FILE.exists():
            # Load .env manually so child inherits vars
            for line in ENV_FILE.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, _, v = line.partition("=")
                    env.setdefault(k.strip(), v.strip())

        log_file = open(log_path, "a")
        proc = subprocess.Popen(
            cmd,
            cwd=str(svc_dir),
            env=env,
            stdout=log_file,
            stderr=log_file,
        )
        pids[svc["name"]] = proc.pid
        print(f"[UP]  {svc['name']:30s}  port={svc['port']}  pid={proc.pid}  log={log_path.name}")

    if pids:
        existing: dict[str, int] = {}
        if PID_FILE.exists():
            for line in PID_FILE.read_text().splitlines():
                parts = line.split("=")
                if len(parts) == 2:
                    existing[parts[0]] = int(parts[1])
        existing.update(pids)
        PID_FILE.write_text("\n".join(f"{k}={v}" for k, v in existing.items()))

    print(f"\nLogs → {LOG_DIR}/")
    print("Stop  → python3 start-services.py --stop")
    print("\nTail all logs:")
    print(f"  tail -f {LOG_DIR}/*.log")


def stop() -> None:
    if not PID_FILE.exists():
        print("No PID file found — nothing to stop.")
        return

    for line in PID_FILE.read_text().splitlines():
        parts = line.split("=")
        if len(parts) != 2:
            continue
        name, pid_str = parts
        try:
            pid = int(pid_str)
            os.kill(pid, signal.SIGTERM)
            print(f"[DOWN] {name:30s}  pid={pid}")
        except ProcessLookupError:
            print(f"[GONE] {name:30s}  pid={pid_str} already stopped")
        except Exception as e:
            print(f"[ERR]  {name}: {e}")

    PID_FILE.unlink()


def status() -> None:
    if not PID_FILE.exists():
        print("No services tracked.")
        return
    for line in PID_FILE.read_text().splitlines():
        parts = line.split("=")
        if len(parts) != 2:
            continue
        name, pid_str = parts
        try:
            pid = int(pid_str)
            os.kill(pid, 0)  # check alive
            print(f"[RUN]  {name:30s}  pid={pid}")
        except ProcessLookupError:
            print(f"[DEAD] {name:30s}  pid={pid_str}")


if __name__ == "__main__":
    args = sys.argv[1:]

    if "--stop" in args or "stop" in args:
        stop()
    elif "--status" in args or "status" in args:
        status()
    else:
        filter_aliases = [a for a in args if not a.startswith("-")] or None
        start(filter_aliases)

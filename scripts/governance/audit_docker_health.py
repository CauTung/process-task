#!/usr/bin/env python3
# ==============================================================================
# audit_docker_health.py - Read-Only Docker Compose Stack Health & Crash Scanner
# Part of process-task skill (Antigravity Customization)
# Never starts/stops/mutates containers. Inspects running compose/project containers
# for OOMKilled, restart loops, unhealthy status, high RAM pressure, and crash logs.
# ==============================================================================

import argparse
import json
import os
import re
import subprocess
import sys
import time


CRASH_LOG_RE = re.compile(
    r"(?:Traceback \(most recent call last\)|PHP Fatal error|FATAL:|panic:|UnhandledPromiseRejection|OutOfMemoryError|Killed process|ENOMEM|Segmentation fault)",
    re.IGNORECASE,
)


def run_cmd(cmd, cwd=None, timeout=15):
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, timeout=timeout)


def discover_containers(repo_dir, explicit=None):
    if explicit:
        return list(explicit)
    for fname in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"):
        if os.path.isfile(os.path.join(repo_dir, fname)):
            res = run_cmd(["docker", "compose", "ps", "-a", "--format", "{{.Name}}"], cwd=repo_dir)
            if res.returncode == 0 and res.stdout.strip():
                return [l.strip() for l in res.stdout.splitlines() if l.strip()]
    return []


def inspect_container(cname, log_tail=40):
    ir = run_cmd(["docker", "inspect", cname])
    if ir.returncode != 0 or not ir.stdout.strip():
        return None
    data = json.loads(ir.stdout)[0]
    state = data.get("State", {})
    status = state.get("Status", "unknown")
    oom = bool(state.get("OOMKilled", False))
    restarts = int(data.get("RestartCount", 0) or 0)
    exit_code = int(state.get("ExitCode", 0) or 0)
    health = (state.get("Health") or {}).get("Status", "none")

    findings = []
    if oom:
        findings.append({"severity": "FAIL", "type": "OOM_KILLED", "message": f"Container `{cname}` was OOMKilled!"})
    if health == "unhealthy":
        findings.append({"severity": "FAIL", "type": "UNHEALTHY", "message": f"Container `{cname}` healthcheck is UNHEALTHY"})
    if status == "restarting":
        findings.append({"severity": "FAIL", "type": "RESTART_LOOP", "message": f"Container `{cname}` is stuck in restarting loop (restarts={restarts})"})
    elif status == "exited" and exit_code != 0:
        findings.append({"severity": "FAIL", "type": "NON_ZERO_EXIT", "message": f"Container `{cname}` exited with code {exit_code}"})
    elif restarts > 0:
        findings.append({"severity": "WARN", "type": "PAST_RESTARTS", "message": f"Container `{cname}` has restarted {restarts} time(s)"})

    log_hits = []
    if status == "running" and log_tail > 0:
        lr = run_cmd(["docker", "logs", "--tail", str(log_tail), cname])
        combined = (lr.stdout or "") + "\n" + (lr.stderr or "")
        for line in combined.splitlines():
            if CRASH_LOG_RE.search(line):
                log_hits.append(line.strip()[:160])
        if log_hits:
            findings.append({"severity": "WARN", "type": "CRASH_LOG_DETECTED", "message": f"Found {len(log_hits)} fatal/crash line(s) in last {log_tail} logs of `{cname}`"})

    return {
        "name": cname,
        "image": (data.get("Config") or {}).get("Image", ""),
        "status": status,
        "health": health,
        "oom_killed": oom,
        "restart_count": restarts,
        "exit_code": exit_code,
        "recent_crash_lines": log_hits[:5],
        "findings": findings,
    }


def main():
    parser = argparse.ArgumentParser(description="Read-Only Docker Compose Stack Health & Crash Scanner")
    parser.add_argument("repo_dir", nargs="?", default=".", help="Target repository directory")
    parser.add_argument("--container", action="append", help="Explicit container name(s)")
    parser.add_argument("--log-tail", type=int, default=40, help="Number of recent log lines to scan (default: 40)")
    parser.add_argument("--output", help="Path to write JSON receipt")
    args = parser.parse_args()

    repo_dir = os.path.abspath(args.repo_dir)
    if run_cmd(["which", "docker"]).returncode != 0:
        print("=== DOCKER HEALTH AUDIT: [SKIPPED] (docker CLI not installed) ===")
        sys.exit(0)

    containers = discover_containers(repo_dir, args.container)
    if not containers:
        print("=== DOCKER HEALTH AUDIT: [SKIPPED] (no compose containers found for repo) ===")
        sys.exit(0)

    inspected = []
    all_findings = []
    for cname in containers:
        info = inspect_container(cname, log_tail=args.log_tail)
        if info:
            inspected.append(info)
            all_findings.extend(info["findings"])

    has_fail = any(f["severity"] == "FAIL" for f in all_findings)
    verdict = "FAIL" if has_fail else ("PASS_WITH_WARNINGS" if all_findings else "PASS")
    receipt = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "repo": repo_dir,
        "verdict": verdict,
        "containers": inspected,
        "findings": all_findings,
    }
    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as fh:
            json.dump(receipt, fh, indent=2)

    print(f"=== DOCKER STACK HEALTH AUDIT: [{verdict}] ({len(inspected)} container(s)) ===")
    for c in inspected:
        print(f"  - {c['name']} ({c['image']}): status={c['status']} health={c['health']} restarts={c['restart_count']} oom={c['oom_killed']}")
        for f in c["findings"]:
            print(f"      [{f['severity']}] {f['type']}: {f['message']}")
    sys.exit(1 if has_fail else 0)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# ==============================================================================
# audit_performance.py - Senior Platform-Agnostic Performance & Resource Profiler
# Part of process-task skill (Antigravity Customization)
# Modes (combinable):
#   1. Web/App CDP Vitals & Leak Probe: --url <URL> [--baseline-url|--compare-live] [--leak-cycles K]
#   2. CLI / Function / In-Container Benchmark: --cmd "<cmd>" [--docker-service SVC] [--runs 10] [--warmup 2]
#   3. Artifact / Bundle / Docker Image Size Budget: --bundle [--artifact PATH] [--docker-image IMG] [--max-delta-kb 50]
#   4. Docker Container Memory/CPU Leak Burst: --docker-stats [--docker-container NAME] [--burst-url URL]
# ==============================================================================

import argparse
import concurrent.futures
import json
import math
import os
import re
import resource
import subprocess
import sys
import time
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))


def run_cmd(cmd, cwd=None, timeout=120):
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, timeout=timeout)


def percentile(values, p):
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, math.ceil((p / 100.0) * len(s)) - 1))
    return round(s[idx], 2)


def summarize_samples(values):
    if not values:
        return {"p50": 0.0, "p95": 0.0, "p99": 0.0, "min": 0.0, "max": 0.0, "cv_pct": 0.0}
    mean = sum(values) / len(values)
    var = sum((x - mean) ** 2 for x in values) / len(values)
    std = math.sqrt(var)
    return {
        "p50": percentile(values, 50),
        "p95": percentile(values, 95),
        "p99": percentile(values, 99),
        "min": round(min(values), 2),
        "max": round(max(values), 2),
        "cv_pct": round((std / mean) * 100.0, 1) if mean > 0 else 0.0,
    }


def parse_size_mb(size_str):
    m = re.match(r"^\s*([0-9.]+)\s*([KMGTP]?i?B)\s*$", str(size_str), re.IGNORECASE)
    if not m:
        return 0.0
    val = float(m.group(1))
    unit = m.group(2).lower()
    factors = {
        "b": 1 / (1024 * 1024),
        "kb": 1 / 1024, "kib": 1 / 1024,
        "mb": 1.0, "mib": 1.0,
        "gb": 1024.0, "gib": 1024.0,
        "tb": 1024.0 * 1024.0, "tib": 1024.0 * 1024.0,
    }
    return round(val * factors.get(unit, 1.0), 2)


def find_project_containers(repo_dir, explicit_container=None):
    if explicit_container:
        return [explicit_container]
    # Try docker compose ps -q first when compose file exists
    for fname in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"):
        if os.path.isfile(os.path.join(repo_dir, fname)):
            res = run_cmd(["docker", "compose", "ps", "--format", "{{.Name}}"], cwd=repo_dir)
            if res.returncode == 0 and res.stdout.strip():
                return [l.strip() for l in res.stdout.splitlines() if l.strip()]
    # Fallback: match running containers by repo basename
    slug = os.path.basename(os.path.abspath(repo_dir)).lower()
    res = run_cmd(["docker", "ps", "--format", "{{.Names}}"])
    if res.returncode == 0:
        return [n.strip() for n in res.stdout.splitlines() if n.strip() and slug in n.strip().lower()]
    return []


def sample_docker_stats(containers):
    if not containers:
        return []
    res = run_cmd(["docker", "stats", "--no-stream", "--format", "{{json .}}"] + containers)
    if res.returncode != 0:
        return []
    out = []
    for line in res.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
            mem_parts = str(d.get("MemUsage", "0B / 0B")).split("/")
            used_mb = parse_size_mb(mem_parts[0])
            limit_mb = parse_size_mb(mem_parts[1]) if len(mem_parts) > 1 else 0.0
            mem_pct = float(str(d.get("MemPerc", "0%")).replace("%", "") or 0)
            cpu_pct = float(str(d.get("CPUPerc", "0%")).replace("%", "") or 0)
            out.append({
                "name": d.get("Name"),
                "cpu_pct": cpu_pct,
                "mem_used_mb": used_mb,
                "mem_limit_mb": limit_mb,
                "mem_pct": mem_pct,
                "pids": int(str(d.get("PIDs", "0")) or 0),
            })
        except Exception:
            pass
    return out


def run_docker_burst_profile(repo_dir, explicit_container, burst_url, burst_requests, concurrency):
    containers = find_project_containers(repo_dir, explicit_container)
    if not containers:
        return {"checked": False, "reason": "No running Docker containers matched project"}

    before = sample_docker_stats(containers)
    burst_summary = None
    if burst_url:
        latencies = []
        errors = 0

        def hit(_):
            t0 = time.perf_counter()
            try:
                with urllib.request.urlopen(burst_url, timeout=10) as resp:
                    resp.read()
                    return (time.perf_counter() - t0) * 1000.0, resp.status >= 500
            except Exception:
                return (time.perf_counter() - t0) * 1000.0, True

        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as ex:
            for ms, err in ex.map(hit, range(burst_requests)):
                latencies.append(ms)
                if err:
                    errors += 1
        during = sample_docker_stats(containers)
        time.sleep(2.0)  # allow GC / pool release
        after = sample_docker_stats(containers)
        burst_summary = {
            "url": burst_url,
            "requests": burst_requests,
            "concurrency": concurrency,
            "error_count": errors,
            "latency_ms": summarize_samples(latencies),
        }
    else:
        during = None
        after = before

    findings = []
    before_map = {c["name"]: c for c in before}
    for c in after:
        b = before_map.get(c["name"])
        if c["mem_pct"] >= 80.0:
            findings.append({"severity": "FAIL", "container": c["name"], "message": f"Container near OOM limit: {c['mem_pct']}% ({c['mem_used_mb']}MB/{c['mem_limit_mb']}MB)"})
        if b and burst_url:
            retained_mb = round(c["mem_used_mb"] - b["mem_used_mb"], 2)
            pid_delta = c["pids"] - b["pids"]
            if retained_mb >= 40.0:
                findings.append({"severity": "WARN", "container": c["name"], "message": f"Retained memory growth after burst: +{retained_mb}MB (before={b['mem_used_mb']}MB -> after={c['mem_used_mb']}MB)"})
            if pid_delta >= 10:
                findings.append({"severity": "WARN", "container": c["name"], "message": f"PID/thread growth not released after burst: +{pid_delta} PIDs"})

    return {
        "checked": True,
        "containers": containers,
        "before": before,
        "during": during,
        "after": after,
        "burst": burst_summary,
        "findings": findings,
    }


def benchmark_command(cmd_str, cwd, runs, warmup, docker_service=None):
    exec_cmd = ["docker", "compose", "exec", "-T", docker_service, "sh", "-lc", cmd_str] if docker_service else ["bash", "-lc", cmd_str]
    cold_ms = None
    for w in range(warmup):
        t0 = time.perf_counter()
        run_cmd(exec_cmd, cwd=cwd)
        if w == 0:
            cold_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    times_ms = []
    failures = 0
    for _ in range(runs):
        t0 = time.perf_counter()
        res = run_cmd(exec_cmd, cwd=cwd)
        dt = (time.perf_counter() - t0) * 1000.0
        times_ms.append(dt)
        if res.returncode != 0:
            failures += 1
    st = summarize_samples(times_ms)
    return {
        "command": cmd_str,
        "docker_service": docker_service,
        "runs": runs,
        "warmup": warmup,
        "cold_ms": cold_ms,
        "failures": failures,
        "latency_ms": st,
        "noisy": st["cv_pct"] > 25.0,
    }


def benchmark_interleaved_pair(cand_cmd, base_cmd, cwd, runs, warmup, docker_service=None):
    """Run candidate & baseline interleaved (A->B->A->B) to neutralize thermal/background drift."""
    c_exec = ["docker", "compose", "exec", "-T", docker_service, "sh", "-lc", cand_cmd] if docker_service else ["bash", "-lc", cand_cmd]
    b_exec = ["docker", "compose", "exec", "-T", docker_service, "sh", "-lc", base_cmd] if docker_service else ["bash", "-lc", base_cmd]
    c_cold = b_cold = None
    for w in range(warmup):
        t0 = time.perf_counter()
        run_cmd(c_exec, cwd=cwd)
        if w == 0:
            c_cold = round((time.perf_counter() - t0) * 1000.0, 2)
        t0 = time.perf_counter()
        run_cmd(b_exec, cwd=cwd)
        if w == 0:
            b_cold = round((time.perf_counter() - t0) * 1000.0, 2)
    c_times, b_times = [], []
    c_fail = b_fail = 0
    for _ in range(runs):
        t0 = time.perf_counter()
        rc = run_cmd(c_exec, cwd=cwd)
        c_times.append((time.perf_counter() - t0) * 1000.0)
        if rc.returncode != 0:
            c_fail += 1
        t0 = time.perf_counter()
        rb = run_cmd(b_exec, cwd=cwd)
        b_times.append((time.perf_counter() - t0) * 1000.0)
        if rb.returncode != 0:
            b_fail += 1
    c_st = summarize_samples(c_times)
    b_st = summarize_samples(b_times)
    return (
        {"command": cand_cmd, "docker_service": docker_service, "runs": runs, "warmup": warmup, "cold_ms": c_cold, "interleaved": True, "failures": c_fail, "latency_ms": c_st, "noisy": c_st["cv_pct"] > 25.0},
        {"command": base_cmd, "docker_service": docker_service, "runs": runs, "warmup": warmup, "cold_ms": b_cold, "interleaved": True, "failures": b_fail, "latency_ms": b_st, "noisy": b_st["cv_pct"] > 25.0},
    )


def audit_artifact_sizes(repo_dir, explicit_artifacts, docker_image, max_delta_kb):
    findings = []
    deltas = []

    # 1. Git-diff tracked build artifacts (assets/, dist/, build/, *.js, *.css, *.wasm, *.apk)
    if os.path.isdir(os.path.join(repo_dir, ".git")):
        st = run_cmd(["git", "-C", repo_dir, "status", "--porcelain"])
        changed = []
        for line in st.stdout.splitlines():
            if not line.strip():
                continue
            p = line[3:].strip()
            if " -> " in p:
                p = p.split(" -> ")[1].strip()
            if p.endswith((".js", ".css", ".mjs", ".wasm", ".apk", ".ipa", ".map")) or p.startswith(("assets/", "dist/", "build/", ".next/")):
                changed.append(p)
        for rel in changed:
            full = os.path.join(repo_dir, rel)
            if not os.path.isfile(full):
                continue
            new_sz = os.path.getsize(full)
            old_res = run_cmd(["git", "-C", repo_dir, "cat-file", "-s", f"HEAD:{rel}"])
            old_sz = int(old_res.stdout.strip()) if old_res.returncode == 0 and old_res.stdout.strip().isdigit() else 0
            delta_kb = round((new_sz - old_sz) / 1024.0, 2)
            deltas.append({"path": rel, "old_kb": round(old_sz / 1024.0, 2), "new_kb": round(new_sz / 1024.0, 2), "delta_kb": delta_kb})
            if delta_kb > max_delta_kb and not rel.endswith(".map"):
                findings.append({"severity": "WARN", "path": rel, "message": f"Bundle/artifact grew by +{delta_kb}KB (budget <=+{max_delta_kb}KB)"})

    for art in explicit_artifacts or []:
        full = art if os.path.isabs(art) else os.path.join(repo_dir, art)
        if os.path.isfile(full):
            deltas.append({"path": art, "new_kb": round(os.path.getsize(full) / 1024.0, 2)})

    image_info = None
    if docker_image:
        ir = run_cmd(["docker", "image", "inspect", docker_image, "--format", "{{.Size}}"])
        if ir.returncode == 0 and ir.stdout.strip().isdigit():
            mb = round(int(ir.stdout.strip()) / (1024 * 1024), 2)
            image_info = {"image": docker_image, "size_mb": mb}
            if mb > 1000:
                findings.append({"severity": "WARN", "path": docker_image, "message": f"Large Docker image: {mb}MB (>1000MB)"})

    return {"deltas": deltas, "docker_image": image_info, "findings": findings}


def main():
    parser = argparse.ArgumentParser(description="Senior Platform-Agnostic Performance & Resource Profiler")
    parser.add_argument("--repo", default=".", help="Target repository directory")
    parser.add_argument("--url", help="Target URL for Web Vitals / Waterfall / Leak CDP audit")
    parser.add_argument("--baseline-url", help="Explicit baseline URL for before/after comparison")
    parser.add_argument("--compare-live", action="store_true", help="Compare preview URL against clean Live URL")
    parser.add_argument("--cdp", help="Explicit CDP URL or port")
    parser.add_argument("--viewport", type=int, default=1440, help="Viewport width for Web Vitals (default: 1440)")
    parser.add_argument("--cache-mode", default="first-visit", choices=["first-visit", "repeat-visitor"], help="Browser cache mode (default: first-visit = clearBrowserCache while keeping CDN warm)")
    parser.add_argument("--mobile-throttle", action="store_true", help="Emulate Mobile 4x CPU slowdown + 4G network throttling")
    parser.add_argument("--block-third-party", action="store_true", help="Block third-party origins to isolate first-party code performance")
    parser.add_argument("--runs", type=int, default=3, help="Measured runs (default: 3 for web, or N for --cmd)")
    parser.add_argument("--warmup", type=int, default=1, help="Warmup runs discarded before measurement (default: 1)")
    parser.add_argument("--leak-cycles", type=int, default=0, help="Run K-cycle GC heap/listener leak probe in browser")
    parser.add_argument("--action", action="append", help="Action to repeat per leak cycle")
    parser.add_argument("--cmd", help="Shell/app command to micro-benchmark (host or --docker-service)")
    parser.add_argument("--baseline-cmd", help="Optional baseline command for p95 regression comparison")
    parser.add_argument("--max-p95-regression-pct", type=float, default=15.0, help="Max allowed p95 regression %% (default: 15)")
    parser.add_argument("--docker-service", help="Run --cmd inside this docker compose service")
    parser.add_argument("--docker-stats", action="store_true", help="Capture Docker container CPU/RAM/PID stats")
    parser.add_argument("--docker-container", help="Explicit Docker container name for stats/burst")
    parser.add_argument("--burst-url", help="Optional HTTP endpoint to hit between before/after docker stats")
    parser.add_argument("--burst-requests", type=int, default=40, help="Requests in Docker burst (default: 40)")
    parser.add_argument("--concurrency", type=int, default=8, help="Parallel workers in Docker burst (default: 8)")
    parser.add_argument("--bundle", action="store_true", help="Audit build bundle / artifact size deltas vs HEAD")
    parser.add_argument("--artifact", action="append", help="Explicit binary/bundle path to record size")
    parser.add_argument("--docker-image", help="Docker image name/tag to inspect size")
    parser.add_argument("--max-delta-kb", type=float, default=50.0, help="Warn if any bundle grows > N KB (default: 50)")
    parser.add_argument("--output", help="Path to write perf_receipt.json")
    args = parser.parse_args()

    repo_dir = os.path.abspath(args.repo)
    report = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "repo": repo_dir, "failures": [], "warnings": []}

    # Auto-enable bundle + docker-stats if no explicit mode chosen
    no_mode = not any([args.url, args.cmd, args.bundle, args.docker_stats, args.artifact, args.docker_image])
    if no_mode:
        args.bundle = True
        args.docker_stats = True

    if args.url:
        wv_script = os.path.join(SKILL_ROOT, "scripts", "visual", "audit_web_vitals.js")
        wv_out = (args.output + ".webvitals.json") if args.output else None
        wv_cmd = ["node", wv_script, args.url, "--repo", repo_dir, "--runs", str(args.runs), "--warmup", str(args.warmup), "--cache-mode", args.cache_mode]
        if args.viewport != 1440 or not args.mobile_throttle:
            wv_cmd += ["--viewport", str(args.viewport)]
        if args.mobile_throttle:
            wv_cmd.append("--mobile-throttle")
        if args.block_third_party:
            wv_cmd.append("--block-third-party")
        if args.baseline_url:
            wv_cmd += ["--baseline-url", args.baseline_url]
        if args.compare_live:
            wv_cmd.append("--compare-live")
        if args.cdp:
            wv_cmd += ["--cdp", args.cdp]
        if args.leak_cycles:
            wv_cmd += ["--leak-cycles", str(args.leak_cycles)]
        for act in (args.action or []):
            wv_cmd += ["--action", act]
        if wv_out:
            wv_cmd += ["--output", wv_out]
        res = run_cmd(wv_cmd, cwd=repo_dir, timeout=180)
        if res.stdout.strip():
            print(res.stdout.strip())
        if res.stderr.strip():
            print(res.stderr.strip(), file=sys.stderr)
        if wv_out and os.path.isfile(wv_out):
            wv_data = json.loads(open(wv_out, encoding="utf-8").read())
            report["web_vitals"] = wv_data
            report["failures"].extend(wv_data.get("failures", []))
            report["warnings"].extend(wv_data.get("warnings", []))
            os.remove(wv_out)
        elif res.returncode != 0:
            report["failures"].append("Web Vitals CDP audit exited non-zero")

    if args.cmd:
        if args.baseline_cmd:
            bench, base_b = benchmark_interleaved_pair(args.cmd, args.baseline_cmd, repo_dir, args.runs, args.warmup, docker_service=args.docker_service)
            report["cmd_benchmark"] = bench
            report["baseline_cmd_benchmark"] = base_b
        else:
            bench = benchmark_command(args.cmd, repo_dir, args.runs, args.warmup, docker_service=args.docker_service)
            base_b = None
            report["cmd_benchmark"] = bench
        print(f"=== CMD BENCHMARK (runs={args.runs}, warmup={args.warmup}, svc={args.docker_service or 'host'}{', interleaved A/B' if base_b else ''}) ===")
        st = bench["latency_ms"]
        cold_tag = f" | cold#1={bench['cold_ms']}ms" if bench.get("cold_ms") is not None else ""
        print(f"  p50={st['p50']}ms | p95={st['p95']}ms | p99={st['p99']}ms | min={st['min']}ms | max={st['max']}ms | CV={st['cv_pct']}%{cold_tag} | fails={bench['failures']}")
        if bench["failures"] > 0:
            report["failures"].append(f"Benchmark command failed {bench['failures']}/{args.runs} runs")
        if bench["noisy"]:
            report["warnings"].append(f"High benchmark variance (CV={st['cv_pct']}%)")
        if base_b:
            b_p95 = base_b["latency_ms"]["p95"]
            pct = round(((st["p95"] - b_p95) / b_p95) * 100.0, 1) if b_p95 > 0 else 0.0
            report["cmd_regression_pct"] = pct
            print(f"  Delta vs Baseline (interleaved): p95 {pct:+.1f}% (candidate={st['p95']}ms vs baseline={b_p95}ms)")
            if pct > args.max_p95_regression_pct:
                report["failures"].append(f"Command p95 regression +{pct}% exceeds budget <=+{args.max_p95_regression_pct}%")

    if args.bundle or args.artifact or args.docker_image:
        art = audit_artifact_sizes(repo_dir, args.artifact, args.docker_image, args.max_delta_kb)
        report["artifacts"] = art
        if art["deltas"] or art["docker_image"]:
            print("=== ARTIFACT / BUNDLE SIZE AUDIT ===")
            for d in art["deltas"]:
                delta_str = f" ({d['delta_kb']:+.2f}KB)" if "delta_kb" in d else ""
                print(f"  - {d['path']}: {d['new_kb']}KB{delta_str}")
            if art["docker_image"]:
                print(f"  - Docker Image {art['docker_image']['image']}: {art['docker_image']['size_mb']}MB")
        for f in art["findings"]:
            report["warnings"].append(f["message"])

    if args.docker_stats or args.docker_container or args.burst_url:
        ds = run_docker_burst_profile(repo_dir, args.docker_container, args.burst_url, args.burst_requests, args.concurrency)
        report["docker_resources"] = ds
        if ds.get("checked"):
            print("=== DOCKER RESOURCE PROFILE ===")
            for c in ds["after"]:
                print(f"  - {c['name']}: CPU={c['cpu_pct']}% | RAM={c['mem_used_mb']}MB/{c['mem_limit_mb']}MB ({c['mem_pct']}%) | PIDs={c['pids']}")
            if ds.get("burst"):
                b = ds["burst"]
                print(f"  Burst ({b['requests']} reqs, c={b['concurrency']}): p50={b['latency_ms']['p50']}ms p95={b['latency_ms']['p95']}ms errors={b['error_count']}")
            for f in ds["findings"]:
                (report["failures"] if f["severity"] == "FAIL" else report["warnings"]).append(f["message"])

    verdict = "FAIL" if report["failures"] else ("PASS_WITH_WARNINGS" if report["warnings"] else "PASS")
    report["verdict"] = verdict
    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
        print(f"\n[Perf Receipt] [{verdict}] -> {args.output}")
    else:
        print(f"\n[Perf Verdict] [{verdict}] (failures={len(report['failures'])}, warnings={len(report['warnings'])})")

    sys.exit(1 if report["failures"] else 0)


if __name__ == "__main__":
    main()

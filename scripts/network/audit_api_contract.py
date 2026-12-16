#!/usr/bin/env python3
# ==============================================================================
# audit_api_contract.py - Senior API Contract, Breaking-Change Diff & Concurrency Prober
# Part of process-task skill (Antigravity Customization)
# Supports: REST, GraphQL, Webhooks; JSON structural breaking-change diff vs baseline;
# dot-path field assertions; adversarial auth/stack-trace leak guard; concurrent burst
# load probing (p50/p95/p99, req/s, 5xx rate); full secret header redaction.
# ==============================================================================

import argparse
import concurrent.futures
import datetime
import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    import jsonschema
    HAS_JSONSCHEMA = True
except ImportError:
    HAS_JSONSCHEMA = False

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False

STACK_TRACE_PATTERNS = [
    r"Traceback \(most recent call last\)",
    r"SQLSTATE\[",
    r"at Object\.<anonymous>",
    r"node_modules/",
    r"Fatal error:.*in\s+/",
    r"Stack trace:\s*\n?#0",
    r"Exception in thread",
    r"goroutine \d+ \[",
]


def sanitize_headers(headers):
    sanitized = {}
    sensitive_keys = {"authorization", "x-shopify-access-token", "cookie", "set-cookie", "x-api-key", "token", "x-auth-token"}
    for k, v in (headers or {}).items():
        if k.lower() in sensitive_keys or "token" in k.lower() or "secret" in k.lower():
            sanitized[k] = "[REDACTED]"
        else:
            sanitized[k] = v
    return sanitized


def execute_request(url, method="GET", headers=None, data=None, timeout=15):
    req_headers = dict(headers or {})
    req_data = None
    if data is not None:
        if isinstance(data, (dict, list)):
            req_data = json.dumps(data).encode("utf-8")
            if not any(k.lower() == "content-type" for k in req_headers):
                req_headers["Content-Type"] = "application/json"
        elif isinstance(data, str):
            req_data = data.encode("utf-8")
            if data.lstrip().startswith(("{", "[")) and not any(k.lower() == "content-type" for k in req_headers):
                req_headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=req_data, headers=req_headers, method=method.upper())
    start_time = time.perf_counter()
    status_code = None
    resp_headers = {}
    resp_body = ""
    error_msg = None

    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            latency_ms = (time.perf_counter() - start_time) * 1000.0
            status_code = response.status
            resp_headers = dict(response.headers)
            resp_body = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        latency_ms = (time.perf_counter() - start_time) * 1000.0
        status_code = e.code
        resp_headers = dict(e.headers) if e.headers else {}
        try:
            resp_body = e.read().decode("utf-8", errors="replace")
        except Exception:
            resp_body = ""
    except Exception as e:
        latency_ms = (time.perf_counter() - start_time) * 1000.0
        error_msg = str(e)

    parsed_json = None
    if resp_body:
        try:
            parsed_json = json.loads(resp_body)
        except Exception:
            pass

    return {
        "status_code": status_code,
        "latency_ms": round(latency_ms, 2),
        "headers": resp_headers,
        "body": resp_body,
        "json": parsed_json,
        "error": error_msg,
    }


def json_type_name(val):
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "boolean"
    if isinstance(val, (int, float)):
        return "number"
    if isinstance(val, str):
        return "string"
    if isinstance(val, list):
        return "array"
    if isinstance(val, dict):
        return "object"
    return type(val).__name__


def diff_json_contract(baseline, candidate, prefix="$"):
    """Detect breaking structural changes: removed fields, type changes, null regressions."""
    breaking = []
    b_type = json_type_name(baseline)
    c_type = json_type_name(candidate)

    if b_type != c_type:
        breaking.append(f"{prefix}: type changed {b_type} -> {c_type}")
        return breaking

    if isinstance(baseline, dict):
        for k, bv in baseline.items():
            path = f"{prefix}.{k}"
            if k not in candidate:
                breaking.append(f"{path}: field removed (was {json_type_name(bv)})")
            else:
                breaking.extend(diff_json_contract(bv, candidate[k], path))
    elif isinstance(baseline, list) and baseline and candidate:
        breaking.extend(diff_json_contract(baseline[0], candidate[0], f"{prefix}[0]"))
    return breaking


def resolve_dot_path(payload, path_expr):
    cur = payload
    parts = [p for p in re.split(r"\.|\[(\d+)\]", path_expr) if p not in (None, "")]
    for part in parts:
        if part == "length" and isinstance(cur, (list, dict, str)):
            return True, len(cur)
        if isinstance(cur, list) and part.isdigit():
            idx = int(part)
            if 0 <= idx < len(cur):
                cur = cur[idx]
            else:
                return False, None
        elif isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False, None
    return True, cur


def evaluate_field_assertion(payload, spec):
    m = re.match(r"^\s*([a-zA-Z0-9_.\[\]]+)\s*(==|!=|>=|<=|>|<|~)\s*(.+?)\s*$", spec)
    if not m:
        ok, val = resolve_dot_path(payload, spec.strip())
        passed = ok and val is not None
        return {
            "target": f"field:{spec.strip()}",
            "expected": "present & non-null",
            "actual": val if ok else "<missing>",
            "passed": passed,
            "message": f"Field '{spec.strip()}' {'present' if passed else 'missing/null'}",
        }
    path_expr, op, raw_expected = m.group(1), m.group(2), m.group(3)
    found, actual = resolve_dot_path(payload, path_expr)
    if not found:
        return {
            "target": f"field:{path_expr}",
            "expected": f"{op} {raw_expected}",
            "actual": "<missing>",
            "passed": False,
            "message": f"Field '{path_expr}' not found in JSON response",
        }

    exp_val = raw_expected
    if raw_expected.lower() == "null":
        exp_val = None
    elif raw_expected.lower() == "true":
        exp_val = True
    elif raw_expected.lower() == "false":
        exp_val = False
    else:
        try:
            exp_val = float(raw_expected) if "." in raw_expected else int(raw_expected)
        except ValueError:
            exp_val = raw_expected.strip("\"'")

    passed = False
    try:
        if op == "==":
            passed = actual == exp_val or str(actual) == str(exp_val)
        elif op == "!=":
            passed = actual != exp_val
        elif op == ">":
            passed = float(actual) > float(exp_val)
        elif op == ">=":
            passed = float(actual) >= float(exp_val)
        elif op == "<":
            passed = float(actual) < float(exp_val)
        elif op == "<=":
            passed = float(actual) <= float(exp_val)
        elif op == "~":
            passed = str(exp_val).lower() in str(actual).lower()
    except Exception:
        passed = False

    return {
        "target": f"field:{path_expr}",
        "expected": f"{op} {raw_expected}",
        "actual": actual,
        "passed": passed,
        "message": f"Field '{path_expr}' observed={actual!r} ({op} {raw_expected})",
    }


def detect_stack_trace_leak(body_text):
    if not body_text:
        return None
    for pat in STACK_TRACE_PATTERNS:
        m = re.search(pat, body_text)
        if m:
            return m.group(0)
    return None


def percentile(values, p):
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, math.ceil((p / 100.0) * len(s)) - 1))
    return round(s[idx], 2)


def classify_http_cache_state(headers_map):
    low = {k.lower(): str(v) for k, v in (headers_map or {}).items()}
    raw = " ".join(low.get(k, "") for k in ("cf-cache-status", "x-cache", "x-vercel-cache", "x-nextjs-cache", "x-fastly-cache")).lower()
    cc = low.get("cache-control", "").lower()
    age_s = low.get("age", "0")
    age = int(age_s) if str(age_s).isdigit() else 0
    if re.search(r"\b(hit|stale|revalidated)\b", raw) or (age > 0 and not re.search(r"\b(miss|bypass|dynamic)\b", raw)):
        return "HIT"
    if re.search(r"\b(miss|expired)\b", raw):
        return "MISS"
    if re.search(r"\b(bypass|dynamic)\b", raw) or re.search(r"\b(no-store|private)\b", cc):
        return "BYPASS"
    return "UNKNOWN"


def run_concurrent_burst(url, method, headers, data, runs, concurrency, expected_status, timeout=15, warmup=0):
    cold_warmup_ms = None
    for w in range(max(0, warmup)):
        wr = execute_request(url, method, headers, data, timeout=timeout)
        if w == 0:
            cold_warmup_ms = wr["latency_ms"]

    t_wall = time.perf_counter()
    latencies = []
    status_counts = {}
    errors_5xx = 0
    net_errors = 0

    def worker(_):
        return execute_request(url, method, headers, data, timeout=timeout)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, concurrency)) as ex:
        for r in ex.map(worker, range(runs)):
            latencies.append(r["latency_ms"])
            sc = r["status_code"]
            key = str(sc) if sc is not None else "NET_ERR"
            status_counts[key] = status_counts.get(key, 0) + 1
            if sc is None:
                net_errors += 1
            elif sc >= 500:
                errors_5xx += 1

    wall_sec = max(0.001, time.perf_counter() - t_wall)
    unexpected_count = sum(cnt for k, cnt in status_counts.items() if k != str(expected_status))
    return {
        "runs": runs,
        "warmup": max(0, warmup),
        "cold_warmup_ms": cold_warmup_ms,
        "concurrency": concurrency,
        "wall_seconds": round(wall_sec, 2),
        "throughput_rps": round(runs / wall_sec, 2),
        "p50_ms": percentile(latencies, 50),
        "p95_ms": percentile(latencies, 95),
        "p99_ms": percentile(latencies, 99),
        "max_ms": round(max(latencies), 2) if latencies else 0.0,
        "status_counts": status_counts,
        "errors_5xx": errors_5xx,
        "network_errors": net_errors,
        "unexpected_status_count": unexpected_count,
    }


def find_forbidden_keys(obj, forbidden_list, path="$"):
    """Detect forbidden fields via dot-path OR deep key match inside JSON payload."""
    hits = []
    if obj is None or not forbidden_list:
        return hits
    for expr in forbidden_list:
        if "." in expr:
            ok, val = resolve_dot_path(obj, expr)
            if ok and val is not None:
                hits.append(f"{expr}={type(val).__name__}")
    simple_keys = {e for e in forbidden_list if "." not in e}
    if simple_keys:
        def walk(node, cur):
            if isinstance(node, dict):
                for k, v in node.items():
                    nxt = f"{cur}.{k}"
                    if k in simple_keys and v is not None:
                        hits.append(nxt)
                    walk(v, nxt)
            elif isinstance(node, list):
                for i, item in enumerate(node[:50]):
                    walk(item, f"{cur}[{i}]")
        walk(obj, path)
    return hits


def run_auth_matrix(default_url, default_method, default_data, matrix_path, timeout=15):
    with open(matrix_path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    cases = raw.get("cases", raw) if isinstance(raw, dict) else raw
    results = []
    assertions = []
    for idx, c in enumerate(cases):
        cname = c.get("name") or f"case_{idx+1}"
        c_url = c.get("url") or default_url
        c_method = c.get("method") or default_method
        c_headers = c.get("headers") or {}
        c_data = c.get("data", default_data)
        exp = c.get("expect_status", 200)
        exp_set = set(exp if isinstance(exp, list) else [exp])
        r = execute_request(c_url, c_method, c_headers, c_data, timeout=timeout)
        st = r["status_code"]
        status_ok = st in exp_set
        leak = detect_stack_trace_leak(r["body"])
        forbid_hits = find_forbidden_keys(r["json"], c.get("forbid_fields") or [])
        field_errs = []
        for ef in (c.get("expect_fields") or []):
            a = evaluate_field_assertion(r["json"], ef)
            if not a["passed"]:
                field_errs.append(a["message"])
        passed = status_ok and not leak and not forbid_hits and not field_errs
        reasons = []
        if not status_ok:
            reasons.append(f"HTTP {st} not in {sorted(exp_set)}")
        if leak:
            reasons.append(f"stack_leak={leak}")
        if forbid_hits:
            reasons.append(f"forbidden_fields_leaked={forbid_hits[:5]}")
        if field_errs:
            reasons.extend(field_errs[:3])
        assertions.append({
            "target": f"auth_matrix:{cname}",
            "expected": f"HTTP {sorted(exp_set)}" + (f", forbid={c.get('forbid_fields')}" if c.get("forbid_fields") else ""),
            "actual": f"HTTP {st}" + (f" ({'; '.join(reasons)})" if reasons else ""),
            "passed": passed,
            "message": f"[{cname}] HTTP {st} OK" if passed else f"[{cname}] FAILED: {'; '.join(reasons)}",
        })
        results.append({
            "name": cname,
            "url": c_url,
            "method": c_method.upper(),
            "status_code": st,
            "latency_ms": r["latency_ms"],
            "forbidden_hits": forbid_hits,
            "stack_leak": leak,
            "passed": passed,
        })
    return results, assertions


def run_barrier_race(url, method, headers, data, n_threads, win_codes, conflict_codes, expect_wins=1, timeout=15):
    """Fire N requests at the exact same millisecond using threading.Barrier to expose race conditions."""
    n = max(2, int(n_threads))
    barrier = threading.Barrier(n, timeout=10.0)
    results = [None] * n

    def worker(idx):
        try:
            barrier.wait()
        except Exception:
            pass
        results[idx] = execute_request(url, method, headers, data, timeout=timeout)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    t0 = time.perf_counter()
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    wall_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    status_counts = {}
    wins = conflicts = errs_5xx = net_errs = unexpected = 0
    leaks = []
    for r in results:
        sc = r["status_code"] if r else None
        k = str(sc) if sc is not None else "NET_ERR"
        status_counts[k] = status_counts.get(k, 0) + 1
        if sc is None:
            net_errs += 1
        elif sc >= 500:
            errs_5xx += 1
        elif sc in win_codes:
            wins += 1
        elif sc in conflict_codes:
            conflicts += 1
        else:
            unexpected += 1
        if r:
            lk = detect_stack_trace_leak(r.get("body", ""))
            if lk:
                leaks.append(lk)

    expected_conflicts = max(0, n - expect_wins)
    passed = (wins == expect_wins and conflicts == expected_conflicts and errs_5xx == 0 and net_errs == 0 and unexpected == 0 and not leaks)
    return {
        "threads": n,
        "wall_ms": wall_ms,
        "wins": wins,
        "expected_wins": expect_wins,
        "conflicts": conflicts,
        "expected_conflicts": expected_conflicts,
        "errors_5xx": errs_5xx,
        "network_errors": net_errs,
        "unexpected": unexpected,
        "status_counts": status_counts,
        "stack_leaks": leaks[:3],
        "passed": passed,
    }


def verify_scenario(
    url,
    method="GET",
    headers=None,
    data=None,
    expected_status=200,
    check_cache=False,
    schema_path=None,
    max_latency=None,
    expect_fields=None,
    baseline_url=None,
    baseline_json_path=None,
    is_graphql=False,
    probe_auth_guard=False,
    runs=1,
    warmup=-1,
    concurrency=1,
    timeout=15,
    auth_matrix_path=None,
    race_once=0,
    race_win_codes=None,
    race_conflict_codes=None,
    race_expect_wins=1,
):
    assertions = []
    auth_matrix_results = None
    race_probe = None

    # Special standalone mode: AuthZ/IDOR Matrix (avoid failing an unauth base GET first)
    if auth_matrix_path:
        auth_matrix_results, m_asserts = run_auth_matrix(url, method, data, auth_matrix_path, timeout=timeout)
        assertions.extend(m_asserts)
        verdict = "PASS" if all(a["passed"] for a in assertions) else "FAIL"
        return {
            "url": url,
            "method": method.upper(),
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "response": {"status_code": None, "latency_ms": 0, "headers": {}, "cache": {}},
            "auth_matrix": auth_matrix_results,
            "verdict": verdict,
            "assertions": assertions,
        }

    # Special standalone mode: Barrier Race-Once (do not consume single-use slot with a base request!)
    if race_once and race_once >= 2:
        win_set = set(race_win_codes or [200, 201])
        conf_set = set(race_conflict_codes or [409, 422, 429])
        race_probe = run_barrier_race(url, method, headers, data, race_once, win_set, conf_set, expect_wins=race_expect_wins, timeout=timeout)
        assertions.append({
            "target": f"barrier_race({race_once}x_simultaneous)",
            "expected": f"wins={race_expect_wins} in {sorted(win_set)}, conflicts={race_once - race_expect_wins} in {sorted(conf_set)}, 5xx=0",
            "actual": f"wins={race_probe['wins']}, conflicts={race_probe['conflicts']}, 5xx={race_probe['errors_5xx']}, statuses={race_probe['status_counts']}",
            "passed": race_probe["passed"],
            "message": f"Barrier race ({race_once} threads, {race_probe['wall_ms']}ms): statuses={race_probe['status_counts']} (wins={race_probe['wins']}/{race_expect_wins}, conflicts={race_probe['conflicts']})",
        })
        verdict = "PASS" if race_probe["passed"] else "FAIL"
        return {
            "url": url,
            "method": method.upper(),
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "response": {"status_code": None, "latency_ms": race_probe["wall_ms"], "headers": {}, "cache": {}},
            "race_probe": race_probe,
            "verdict": verdict,
            "assertions": assertions,
        }

    res = execute_request(url, method, headers, data, timeout=timeout)

    # 1. Status Code assertion
    actual_status = res["status_code"]
    assertions.append({
        "target": "status_code",
        "expected": expected_status,
        "actual": actual_status,
        "passed": actual_status == expected_status,
        "message": f"Expected HTTP {expected_status}, received {actual_status}" + (f" ({res['error']})" if res["error"] else ""),
    })

    # 2. Stack trace leak check on primary response
    leak_hit = detect_stack_trace_leak(res["body"])
    if leak_hit:
        assertions.append({
            "target": "security:stack_trace_leak",
            "expected": "Zero internal stack trace in response",
            "actual": leak_hit,
            "passed": False,
            "message": f"Internal error/stack trace leaked in response body: `{leak_hit}`",
        })

    # 3. GraphQL errors array check
    if is_graphql:
        gql_errs = res["json"].get("errors") if isinstance(res["json"], dict) else None
        gql_ok = isinstance(res["json"], dict) and not gql_errs
        assertions.append({
            "target": "graphql_errors",
            "expected": "Zero GraphQL errors",
            "actual": len(gql_errs) if isinstance(gql_errs, list) else ("non-JSON" if res["json"] is None else 0),
            "passed": gql_ok,
            "message": "GraphQL response returned zero errors" if gql_ok else f"GraphQL returned errors: {str(gql_errs)[:160]}",
        })

    # 4. Latency assertion
    if max_latency:
        assertions.append({
            "target": "latency_ms",
            "expected": f"<= {max_latency}ms",
            "actual": f"{res['latency_ms']}ms",
            "passed": res["latency_ms"] <= max_latency,
            "message": f"Latency {res['latency_ms']}ms vs threshold {max_latency}ms",
        })

    # 5. Cache Headers assertion
    resp_h = {k.lower(): v for k, v in res["headers"].items()}
    cf_cache = resp_h.get("cf-cache-status")
    cache_ctrl = resp_h.get("cache-control")
    age = resp_h.get("age")
    etag = resp_h.get("etag")
    is_cached = cf_cache in ["HIT", "REVALIDATED"] or (age is not None and str(age).isdigit() and int(age) > 0)

    if check_cache:
        cache_passed = any([cf_cache, cache_ctrl, age, etag])
        assertions.append({
            "target": "cache_headers",
            "expected": "Present (cf-cache-status / cache-control / age / etag)",
            "actual": {"cf-cache-status": cf_cache, "cache-control": cache_ctrl, "age": age, "etag": etag},
            "passed": cache_passed,
            "message": f"Cache presence verified: cf-cache-status={cf_cache}, age={age}",
        })

    # 6. JSON Schema validation
    if schema_path:
        schema_passed = False
        if not HAS_JSONSCHEMA:
            schema_msg = "jsonschema module not available"
        elif not os.path.exists(schema_path):
            schema_msg = f"Schema file not found: {schema_path}"
        elif res["json"] is None:
            schema_msg = "Response body is not valid JSON"
        else:
            try:
                schema_data = json.loads(open(schema_path, encoding="utf-8").read())
                jsonschema.validate(instance=res["json"], schema=schema_data)
                schema_passed = True
                schema_msg = "Response payload conforms to JSON Schema"
            except Exception as e:
                schema_msg = f"Schema validation failed: {e}"
        assertions.append({
            "target": "json_schema",
            "expected": schema_path,
            "actual": "Valid" if schema_passed else "Invalid",
            "passed": schema_passed,
            "message": schema_msg,
        })

    # 7. Dot-path field assertions
    for fspec in (expect_fields or []):
        if res["json"] is None:
            assertions.append({
                "target": f"field:{fspec}",
                "expected": fspec,
                "actual": "<non-JSON>",
                "passed": False,
                "message": "Cannot assert fields on non-JSON response",
            })
        else:
            assertions.append(evaluate_field_assertion(res["json"], fspec))

    # 8. Deep JSON Structural Breaking-Change Diff vs Baseline
    breaking_changes = []
    if baseline_url or baseline_json_path:
        base_json = None
        if baseline_json_path and os.path.isfile(baseline_json_path):
            base_json = json.loads(open(baseline_json_path, encoding="utf-8").read())
        elif baseline_url:
            base_res = execute_request(baseline_url, method, headers, data, timeout=timeout)
            base_json = base_res["json"]
        if base_json is not None and res["json"] is not None:
            breaking_changes = diff_json_contract(base_json, res["json"])
            assertions.append({
                "target": "breaking_change_diff",
                "expected": "Zero removed fields or type changes vs baseline",
                "actual": f"{len(breaking_changes)} breaking change(s)",
                "passed": len(breaking_changes) == 0,
                "message": "Backward-compatible JSON contract" if not breaking_changes else "; ".join(breaking_changes[:5]),
            })
        else:
            assertions.append({
                "target": "breaking_change_diff",
                "expected": "Valid JSON on both baseline & candidate",
                "actual": "Missing JSON",
                "passed": False,
                "message": "Could not parse baseline or candidate JSON for contract diff",
            })

    # 9. Adversarial Auth & Malformed Payload Guard
    if probe_auth_guard:
        has_auth = any(k.lower() in ("authorization", "cookie", "x-api-key", "x-shopify-access-token", "x-auth-token") for k in (headers or {}))
        if has_auth:
            stripped_h = {k: v for k, v in (headers or {}).items() if k.lower() not in ("authorization", "cookie", "x-api-key", "x-shopify-access-token", "x-auth-token")}
            unauth_res = execute_request(url, method, stripped_h, data, timeout=timeout)
            unauth_blocked = unauth_res["status_code"] in (401, 403, 404, 302)
            assertions.append({
                "target": "security:auth_guard",
                "expected": "401/403/302 when auth headers stripped",
                "actual": unauth_res["status_code"],
                "passed": unauth_blocked,
                "message": f"Unauthenticated request returned HTTP {unauth_res['status_code']}",
            })
            unauth_leak = detect_stack_trace_leak(unauth_res["body"])
            if unauth_leak:
                assertions.append({
                    "target": "security:unauth_stack_leak",
                    "expected": "Zero stack trace on unauth error",
                    "actual": unauth_leak,
                    "passed": False,
                    "message": f"Stack trace leaked on unauthenticated response: `{unauth_leak}`",
                })
        if method.upper() in ("POST", "PUT", "PATCH"):
            bad_res = execute_request(url, method, headers, "{invalid_json:::", timeout=timeout)
            bad_leak = detect_stack_trace_leak(bad_res["body"])
            bad_ok = (bad_res["status_code"] is not None and bad_res["status_code"] < 500) and not bad_leak
            assertions.append({
                "target": "security:malformed_json_guard",
                "expected": "4xx without stack trace on malformed JSON",
                "actual": f"HTTP {bad_res['status_code']}" + (f" (leak: {bad_leak})" if bad_leak else ""),
                "passed": bad_ok,
                "message": "Graceful 4xx handling on malformed JSON" if bad_ok else f"Malformed JSON caused HTTP {bad_res['status_code']} or stack leak",
            })

    # 10. Concurrent Burst Load Probe
    burst = None
    eff_warmup = (1 if runs >= 5 else 0) if warmup < 0 else warmup
    if runs > 1:
        burst = run_concurrent_burst(url, method, headers, data, runs, concurrency, expected_status, timeout=timeout, warmup=eff_warmup)
        burst_ok = burst["errors_5xx"] == 0 and burst["network_errors"] == 0 and burst["unexpected_status_count"] == 0
        if max_latency and burst["p95_ms"] > max_latency:
            burst_ok = False
        cold_note = f" cold_warmup={burst['cold_warmup_ms']}ms" if burst.get("cold_warmup_ms") is not None else ""
        assertions.append({
            "target": f"concurrency_burst({runs}x,c={concurrency},warmup={eff_warmup})",
            "expected": f"0 errors" + (f", p95<={max_latency}ms" if max_latency else ""),
            "actual": f"p50={burst['p50_ms']}ms p95={burst['p95_ms']}ms p99={burst['p99_ms']}ms{cold_note} 5xx={burst['errors_5xx']} net_err={burst['network_errors']} rps={burst['throughput_rps']}",
            "passed": burst_ok,
            "message": f"Burst completed: p50={burst['p50_ms']}ms p95={burst['p95_ms']}ms p99={burst['p99_ms']}ms{cold_note} ({burst['throughput_rps']} req/s, statuses={burst['status_counts']})",
        })

    all_passed = all(a["passed"] for a in assertions)
    verdict = "PASS" if all_passed else "FAIL"
    cache_state = classify_http_cache_state(res["headers"])
    server_timing = res["headers"].get("server-timing", "")

    return {
        "url": url,
        "method": method.upper(),
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "response": {
            "status_code": actual_status,
            "latency_ms": res["latency_ms"],
            "headers": sanitize_headers(res["headers"]),
            "cache": {
                "state": cache_state,
                "cf_cache_status": cf_cache,
                "cache_control": cache_ctrl,
                "age": age,
                "etag": etag,
                "server_timing": server_timing,
                "is_cached": is_cached,
            },
        },
        "breaking_changes": breaking_changes,
        "burst": burst,
        "verdict": verdict,
        "assertions": assertions,
    }


def main():
    parser = argparse.ArgumentParser(description="Senior API Contract, Breaking-Change Diff & Concurrency Prober")
    parser.add_argument("--url", help="Target endpoint URL")
    parser.add_argument("--method", default="GET", help="HTTP Method (GET, POST, PUT, PATCH, DELETE)")
    parser.add_argument("--header", action="append", help="HTTP header 'Key: Value'")
    parser.add_argument("--data", help="Request body string or JSON")
    parser.add_argument("--graphql-query", help="Inline GraphQL query string (auto-POST JSON)")
    parser.add_argument("--graphql-file", help="Path to .graphql query file")
    parser.add_argument("--graphql-vars", help="JSON string of GraphQL variables")
    parser.add_argument("--expect-status", type=int, default=200, help="Expected HTTP status code")
    parser.add_argument("--expect-field", action="append", help="Dot-path JSON assertion (e.g. 'data.items.length>0', 'status==ok')")
    parser.add_argument("--check-cache", action="store_true", help="Assert CDN/Cache headers")
    parser.add_argument("--schema", help="Path to JSON Schema file to validate response body")
    parser.add_argument("--baseline-url", help="Baseline endpoint URL for JSON breaking-change diff")
    parser.add_argument("--baseline-json", help="Saved baseline JSON file for breaking-change diff")
    parser.add_argument("--probe-auth-guard", action="store_true", help="Test unauthenticated & malformed payload boundaries")
    parser.add_argument("--auth-matrix", help="Path to JSON role/IDOR AuthZ matrix file (401/403/404/200 + forbid_fields)")
    parser.add_argument("--race-once", type=int, default=0, help="Fire N simultaneous requests via threading.Barrier to test race conditions / optimistic locks")
    parser.add_argument("--race-expect-win", default="200,201", help="Comma-separated winning HTTP codes for --race-once (default: 200,201)")
    parser.add_argument("--race-expect-conflict", default="409,422,429", help="Comma-separated rejected HTTP codes for --race-once (default: 409,422,429)")
    parser.add_argument("--race-expect-win-count", type=int, default=1, help="Expected number of winning requests in --race-once (default: 1)")
    parser.add_argument("--runs", type=int, default=1, help="Concurrent burst request count (e.g. 20)")
    parser.add_argument("--warmup", type=int, default=-1, help="Warmup requests before burst (default: auto = 1 when runs>=5, else 0)")
    parser.add_argument("--concurrency", type=int, default=4, help="Parallel threads during --runs burst (default: 4)")
    parser.add_argument("--max-latency", type=float, help="Maximum latency / p95 allowed in ms")
    parser.add_argument("--timeout", type=float, default=15.0, help="Per-request timeout in seconds")
    parser.add_argument("--scenario", help="Path to scenario JSON/YAML file")
    parser.add_argument("--output", help="Path to write JSON receipt")
    args = parser.parse_args()

    headers = {}
    if args.scenario:
        if not os.path.exists(args.scenario):
            print(f"Error: Scenario file not found: {args.scenario}", file=sys.stderr)
            sys.exit(1)
        with open(args.scenario, "r", encoding="utf-8") as f:
            sc = yaml.safe_load(f) if (args.scenario.endswith((".yaml", ".yml")) and HAS_YAML) else json.load(f)
        url = sc.get("url")
        method = sc.get("method", "GET")
        headers = sc.get("headers", {})
        data = sc.get("data")
        expect_status = sc.get("expect_status", 200)
        check_cache = sc.get("check_cache", False)
        schema_path = sc.get("schema")
        max_latency = sc.get("max_latency")
        expect_fields = sc.get("expect_fields", [])
        is_graphql = sc.get("graphql", False)
    else:
        if not args.url:
            print("Error: --url or --scenario required.", file=sys.stderr)
            sys.exit(1)
        url = args.url
        method = args.method
        for h in (args.header or []):
            if ":" in h:
                k, v = h.split(":", 1)
                headers[k.strip()] = v.strip()
        data = args.data
        expect_status = args.expect_status
        check_cache = args.check_cache
        schema_path = args.schema
        max_latency = args.max_latency
        expect_fields = args.expect_field or []
        is_graphql = False
        if args.graphql_query or args.graphql_file:
            is_graphql = True
            method = "POST"
            q_text = args.graphql_query or open(args.graphql_file, encoding="utf-8").read()
            gql_vars = json.loads(args.graphql_vars) if args.graphql_vars else {}
            data = {"query": q_text, "variables": gql_vars}

    receipt = verify_scenario(
        url=url,
        method=method,
        headers=headers,
        data=data,
        expected_status=expect_status,
        check_cache=check_cache,
        schema_path=schema_path,
        max_latency=max_latency,
        expect_fields=expect_fields,
        baseline_url=args.baseline_url,
        baseline_json_path=args.baseline_json,
        is_graphql=is_graphql,
        probe_auth_guard=args.probe_auth_guard,
        runs=args.runs,
        warmup=args.warmup,
        concurrency=args.concurrency,
        timeout=args.timeout,
        auth_matrix_path=args.auth_matrix,
        race_once=args.race_once,
        race_win_codes=[int(x) for x in args.race_expect_win.split(",") if x.strip().isdigit()],
        race_conflict_codes=[int(x) for x in args.race_expect_conflict.split(",") if x.strip().isdigit()],
        race_expect_wins=args.race_expect_win_count,
    )

    verdict = receipt["verdict"]
    print(f"=== API CONTRACT VERIFICATION: [{verdict}] ===")
    print(f"URL: {receipt['method']} {receipt['url']}")
    print(f"Status: {receipt['response']['status_code']} | Latency: {receipt['response']['latency_ms']}ms\n")
    print("Assertions:")
    for a in receipt["assertions"]:
        mark = "[PASS]" if a["passed"] else "[FAIL]"
        print(f"  {mark} {a['target']}: {a['message']}")

    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(receipt, f, indent=2)
        print(f"\nReceipt saved to: {args.output}")

    sys.exit(0 if verdict == "PASS" else 1)


if __name__ == "__main__":
    main()

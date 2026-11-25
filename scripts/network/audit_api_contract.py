#!/usr/bin/env python3
# ==============================================================================
# audit_api_contract.py - Automated API & Cache Contract Verifier
# Part of process-task skill (Antigravity Customization)
# Usage: ./scripts/network/audit_api_contract.py --url <URL> [OPTIONS]
#        ./scripts/network/audit_api_contract.py --scenario <SCENARIO_JSON>
# Example: ./scripts/network/audit_api_contract.py --url "https://api.example.com/items" --expect-status 200 --check-cache
# ==============================================================================

import argparse
import datetime
import json
import os
import re
import sys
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


def sanitize_headers(headers):
    sanitized = {}
    sensitive_keys = {"authorization", "x-shopify-access-token", "cookie", "set-cookie", "x-api-key", "token"}
    for k, v in headers.items():
        if k.lower() in sensitive_keys:
            sanitized[k] = "[REDACTED]"
        else:
            sanitized[k] = v
    return sanitized


def execute_request(url, method="GET", headers=None, data=None, timeout=15):
    req_headers = headers or {}
    req_data = None
    if data:
        if isinstance(data, dict):
            req_data = json.dumps(data).encode("utf-8")
            if "Content-Type" not in req_headers and "content-type" not in req_headers:
                req_headers["Content-Type"] = "application/json"
        elif isinstance(data, str):
            req_data = data.encode("utf-8")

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
        resp_headers = dict(e.headers)
        resp_body = e.read().decode("utf-8", errors="replace")
    except Exception as e:
        latency_ms = (time.perf_counter() - start_time) * 1000.0
        error_msg = str(e)

    # Parse JSON if applicable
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
        "error": error_msg
    }


def verify_scenario(url, method, headers, data, expected_status, check_cache, schema_path, max_latency):
    res = execute_request(url, method, headers, data)
    assertions = []

    # 1. Status Code assertion
    actual_status = res["status_code"]
    status_passed = actual_status == expected_status
    assertions.append({
        "target": "status_code",
        "expected": expected_status,
        "actual": actual_status,
        "passed": status_passed,
        "message": f"Expected HTTP {expected_status}, received {actual_status}"
    })

    # 2. Latency assertion
    if max_latency:
        latency_passed = res["latency_ms"] <= max_latency
        assertions.append({
            "target": "latency_ms",
            "expected": f"<= {max_latency}ms",
            "actual": f"{res['latency_ms']}ms",
            "passed": latency_passed,
            "message": f"Latency {res['latency_ms']}ms within threshold {max_latency}ms"
        })

    # 3. Cache Headers assertion
    resp_h = {k.lower(): v for k, v in res["headers"].items()}
    cf_cache = resp_h.get("cf-cache-status")
    cache_ctrl = resp_h.get("cache-control")
    age = resp_h.get("age")
    etag = resp_h.get("etag")
    is_cached = cf_cache in ["HIT", "REVALIDATED"] or (age is not None and int(age or 0) > 0)

    if check_cache:
        cache_passed = any([cf_cache, cache_ctrl, age, etag])
        assertions.append({
            "target": "cache_headers",
            "expected": "Present (cf-cache-status / cache-control / age / etag)",
            "actual": {
                "cf-cache-status": cf_cache,
                "cache-control": cache_ctrl,
                "age": age,
                "etag": etag
            },
            "passed": cache_passed,
            "message": f"Cache presence verified: cf-cache-status={cf_cache}, age={age}"
        })

    # 4. JSON Schema validation
    if schema_path:
        schema_passed = False
        schema_msg = ""
        if not HAS_JSONSCHEMA:
            schema_msg = "jsonschema module not available"
        elif not os.path.exists(schema_path):
            schema_msg = f"Schema file not found: {schema_path}"
        elif res["json"] is None:
            schema_msg = "Response body is not valid JSON"
        else:
            try:
                with open(schema_path, "r", encoding="utf-8") as sf:
                    schema_data = json.load(sf)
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
            "message": schema_msg
        })

    all_passed = all(a["passed"] for a in assertions)
    verdict = "PASS" if all_passed else "FAIL"

    receipt = {
        "url": url,
        "method": method.upper(),
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "response": {
            "status_code": actual_status,
            "latency_ms": res["latency_ms"],
            "headers": sanitize_headers(res["headers"]),
            "cache": {
                "cf_cache_status": cf_cache,
                "cache_control": cache_ctrl,
                "age": age,
                "etag": etag,
                "is_cached": is_cached
            }
        },
        "verdict": verdict,
        "assertions": assertions
    }

    return receipt


def main():
    parser = argparse.ArgumentParser(description="API & Cache Contract Verifier")
    parser.add_argument("--url", help="Target endpoint URL")
    parser.add_argument("--method", default="GET", help="HTTP Method (GET, POST, PUT, DELETE)")
    parser.add_argument("--header", action="append", help="HTTP header 'Key: Value'")
    parser.add_argument("--data", help="Request body string or JSON")
    parser.add_argument("--expect-status", type=int, default=200, help="Expected HTTP status code")
    parser.add_argument("--check-cache", action="store_true", help="Assert CDN/Cache headers")
    parser.add_argument("--schema", help="Path to JSON Schema file to validate response body")
    parser.add_argument("--max-latency", type=float, help="Maximum latency allowed in ms")
    parser.add_argument("--scenario", help="Path to scenario JSON/YAML file")
    parser.add_argument("--output", help="Path to write JSON receipt")

    args = parser.parse_args()

    # Load from scenario file if given
    if args.scenario:
        if not os.path.exists(args.scenario):
            print(f"Error: Scenario file not found: {args.scenario}", file=sys.stderr)
            sys.exit(1)
        with open(args.scenario, "r", encoding="utf-8") as f:
            if args.scenario.endswith((".yaml", ".yml")) and HAS_YAML:
                sc = yaml.safe_load(f)
            else:
                sc = json.load(f)

        url = sc.get("url")
        method = sc.get("method", "GET")
        headers = sc.get("headers", {})
        data = sc.get("data")
        expect_status = sc.get("expect_status", 200)
        check_cache = sc.get("check_cache", False)
        schema_path = sc.get("schema")
        max_latency = sc.get("max_latency")
    else:
        if not args.url:
            print("Error: --url or --scenario required.", file=sys.stderr)
            sys.exit(1)
        url = args.url
        method = args.method
        headers = {}
        if args.header:
            for h in args.header:
                if ":" in h:
                    k, v = h.split(":", 1)
                    headers[k.strip()] = v.strip()
        data = args.data
        expect_status = args.expect_status
        check_cache = args.check_cache
        schema_path = args.schema
        max_latency = args.max_latency

    receipt = verify_scenario(url, method, headers, data, expect_status, check_cache, schema_path, max_latency)

    verdict = receipt["verdict"]
    print(f"=== API CONTRACT VERIFICATION: [{verdict}] ===")
    print(f"URL: {receipt['method']} {receipt['url']}")
    print(f"Status: {receipt['response']['status_code']} | Latency: {receipt['response']['latency_ms']}ms\n")

    print("Assertions:")
    for a in receipt["assertions"]:
        mark = "[PASS]" if a["passed"] else "[FAIL]"
        print(f"  {mark} {a['target']}: {a['message']}")

    if receipt["response"]["cache"]["cf_cache_status"] or receipt["response"]["cache"]["age"]:
        print(f"\nCDN Cache: cf-cache-status={receipt['response']['cache']['cf_cache_status']} | age={receipt['response']['cache']['age']}")

    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(receipt, f, indent=2)
        print(f"\nReceipt saved to: {args.output}")

    if verdict != "PASS":
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()

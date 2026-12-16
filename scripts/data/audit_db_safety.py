#!/usr/bin/env python3
# ==============================================================================
# audit_db_safety.py - Senior Zero-Downtime Migration, Query Plan & DB Health Auditor
# Part of process-task skill (Antigravity Customization)
# Capabilities (0 external dependencies, Docker-First):
#   1. Zero-Downtime Migration Lock Analyzer on git diff (SQL, Prisma, Drizzle,
#      Alembic, Flyway, Knex, TypeORM, Rails, Magento db_schema.xml)
#   2. Read-Only Deep Query Plan Analyzer (Postgres EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
#      inside BEGIN READ ONLY ... ROLLBACK; MySQL/MariaDB EXPLAIN FORMAT=JSON; SQLite EXPLAIN QUERY PLAN)
#      - Auto-executes inside project Docker DB container (`docker exec`) or host psql / SQLite
#      - Ignores benign Seq Scan on tiny tables (<500 rows); flags row-estimate drift (>10x),
#        external disk sorts, filesort/temp tables, high disk reads, slow execution
#   3. Live DB Pool & Lock Health (`--db-health`): active vs max_connections, lock waits, long queries
# ==============================================================================

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import time


def run_cmd(cmd, cwd=None, timeout=30, input_text=None):
    return subprocess.run(cmd, cwd=cwd, input=input_text, text=True, capture_output=True, timeout=timeout)


MIGRATION_PATH_RE = re.compile(
    r"(?:migrations?/|alembic/|prisma/.*\.(?:sql|prisma)|drizzle/.*\.sql|db/migrate/|db_schema\.xml|\.sql$)",
    re.IGNORECASE,
)

MIGRATION_RULES = [
    (
        "LOCK_NON_CONCURRENT_INDEX",
        "HIGH",
        re.compile(r"\bCREATE\s+(?:UNIQUE\s+)?INDEX\s+(?!CONCURRENTLY\b)", re.IGNORECASE),
        "Non-concurrent CREATE INDEX acquires a write lock on the table in Postgres/MySQL. Prefer `CREATE INDEX CONCURRENTLY` (or `ALGORITHM=INPLACE, LOCK=NONE` in MySQL).",
    ),
    (
        "LOCK_ALTER_COLUMN_TYPE",
        "HIGH",
        re.compile(r"\bALTER\s+TABLE\b.*?\b(?:ALTER\s+COLUMN\b.*?\bTYPE\b|MODIFY\s+COLUMN\b)", re.IGNORECASE),
        "ALTER/MODIFY COLUMN TYPE can trigger a full table rewrite and AccessExclusiveLock. Use expand-and-contract (new column -> backfill -> swap).",
    ),
    (
        "LOCK_NOT_NULL_NO_DEFAULT",
        "HIGH",
        re.compile(r"\bADD\s+(?:COLUMN\s+)?[^\n,;]+\bNOT\s+NULL\b(?![^\n,;]*\bDEFAULT\b)", re.IGNORECASE),
        "ADD COLUMN ... NOT NULL without a safe DEFAULT fails on non-empty tables or rewrites table. Add nullable -> backfill -> validate constraint NOT VALID -> VALIDATE.",
    ),
    (
        "DESTRUCTIVE_DROP_OR_TRUNCATE",
        "CRITICAL",
        re.compile(r"\b(?:DROP\s+(?:TABLE|COLUMN|DATABASE|SCHEMA)|TRUNCATE\s+TABLE?)\b", re.IGNORECASE),
        "Destructive DROP/TRUNCATE detected. Verify expand-and-contract deprecation & backup/rollback plan before running in production.",
    ),
    (
        "DESTRUCTIVE_DML_NO_WHERE",
        "CRITICAL",
        re.compile(r"^\s*(?:DELETE\s+FROM|UPDATE\s+\S+\s+SET)\b(?![^\n;]*\bWHERE\b)", re.IGNORECASE),
        "Unbounded DELETE/UPDATE without a WHERE clause in migration script.",
    ),
    (
        "PRISMA_REQUIRED_FIELD_NO_DEFAULT",
        "HIGH",
        re.compile(r"^\s*[a-zA-Z_][a-zA-Z0-9_]*\s+(?:String|Int|Float|Boolean|DateTime|Decimal|BigInt|Json)\s*(?:$|\s+@(?![^\n]*@default\b))"),
        "New required Prisma field without `@default(...)` may block zero-downtime deploy on existing rows.",
    ),
]


def get_added_diff_lines(repo_dir, base_branch=None):
    """Return list of (file_path, line_num, added_text) from working diff + branch diff."""
    results = []
    if not os.path.isdir(os.path.join(repo_dir, ".git")):
        return results

    diff_cmd = ["git", "-C", repo_dir, "diff", "--unified=0"]
    if base_branch:
        diff_cmd = ["git", "-C", repo_dir, "diff", "--unified=0", f"origin/{base_branch}...HEAD"]
    res = run_cmd(diff_cmd)
    diff_text = res.stdout
    if base_branch:
        wt = run_cmd(["git", "-C", repo_dir, "diff", "--unified=0"])
        diff_text += "\n" + wt.stdout

    cur_file = None
    cur_line = 0
    for raw in diff_text.splitlines():
        if raw.startswith("diff --git"):
            m = re.search(r"b/(.+)$", raw)
            cur_file = m.group(1) if m else None
            cur_line = 0
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            cur_line = int(m.group(1)) if m else 0
        elif raw.startswith("+") and not raw.startswith("+++") and cur_file:
            results.append((cur_file, cur_line, raw[1:]))
            cur_line += 1

    # Also include untracked migration files
    st = run_cmd(["git", "-C", repo_dir, "status", "--porcelain"])
    for line in st.stdout.splitlines():
        if line.startswith("?? "):
            rel = line[3:].strip()
            full = os.path.join(repo_dir, rel)
            if os.path.isfile(full) and MIGRATION_PATH_RE.search(rel):
                try:
                    for idx, txt in enumerate(open(full, encoding="utf-8", errors="ignore"), 1):
                        results.append((rel, idx, txt.rstrip("\n")))
                except Exception:
                    pass
    return results


def _split_sql_statements(file_lines):
    """Reconstruct semicolon-delimited SQL statements with accurate start line numbers."""
    statements = []
    buf = []
    start_ln = None
    in_block_comment = False

    for ln, raw in file_lines:
        s = raw
        if in_block_comment:
            end_idx = s.find("*/")
            if end_idx == -1:
                continue
            s = s[end_idx + 2:]
            in_block_comment = False
        # Strip inline /* ... */ comments
        s = re.sub(r"/\*.*?\*/", " ", s)
        if "/*" in s:
            s = s[:s.index("/*")]
            in_block_comment = True
        # Strip single-line SQL/hash comments
        s = re.sub(r"--.*$", "", s).strip()
        if not s or s.startswith(("//", "#")):
            continue
        if start_ln is None:
            start_ln = ln
        parts = s.split(";")
        for i, part in enumerate(parts):
            seg = part.strip()
            if seg:
                if start_ln is None:
                    start_ln = ln
                buf.append(seg)
            if i < len(parts) - 1:
                if buf:
                    stmt = re.sub(r"\s+", " ", " ".join(buf)).strip()
                    if stmt:
                        statements.append((start_ln, stmt))
                    buf = []
                    start_ln = None
    if buf:
        stmt = re.sub(r"\s+", " ", " ".join(buf)).strip()
        if stmt:
            statements.append((start_ln or 1, stmt))
    return statements


def audit_migrations_in_diff(repo_dir, explicit_files=None):
    findings = []
    scanned_files = set()
    lines_by_file = {}

    if explicit_files:
        for f in explicit_files:
            full = f if os.path.isabs(f) else os.path.join(repo_dir, f)
            if os.path.isfile(full):
                scanned_files.add(f)
                lines_by_file.setdefault(f, [])
                for idx, txt in enumerate(open(full, encoding="utf-8", errors="ignore"), 1):
                    lines_by_file[f].append((idx, txt.rstrip("\n")))
    else:
        for fp, ln, txt in get_added_diff_lines(repo_dir):
            if MIGRATION_PATH_RE.search(fp):
                scanned_files.add(fp)
                lines_by_file.setdefault(fp, []).append((ln, txt))

    for fp, flines in lines_by_file.items():
        is_prisma = fp.endswith(".prisma")
        if is_prisma:
            units = [
                (ln, txt.strip())
                for ln, txt in flines
                if txt.strip() and not txt.strip().startswith(("--", "//", "#", "/*", "*"))
            ]
        else:
            units = _split_sql_statements(flines)

        for ln, unit_text in units:
            for rule_id, sev, pat, msg in MIGRATION_RULES:
                if rule_id.startswith("PRISMA_") and not is_prisma:
                    continue
                if not rule_id.startswith("PRISMA_") and is_prisma:
                    continue
                if pat.search(unit_text):
                    findings.append({
                        "rule": rule_id,
                        "severity": sev,
                        "file": fp,
                        "line": ln,
                        "snippet": unit_text[:140],
                        "message": msg,
                    })

    return {"scanned_files": sorted(scanned_files), "findings": findings}


def assert_read_only_sql(sql_text):
    cleaned = re.sub(r"/\*.*?\*/", " ", sql_text, flags=re.DOTALL)
    cleaned = re.sub(r"--[^\n]*", " ", cleaned).strip()
    if not cleaned:
        raise ValueError("Empty SQL query.")
    # Reject multiple statements separated by semicolon
    no_trailing = cleaned.rstrip(";").strip()
    if ";" in no_trailing:
        raise ValueError("Multiple SQL statements are forbidden in read-only EXPLAIN mode.")
    if not re.match(r"^(?:SELECT|WITH)\b", no_trailing, re.IGNORECASE):
        raise ValueError("READ-ONLY GUARD: Only SELECT / WITH queries are permitted.")
    forbidden = re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|CALL|EXEC)\b", no_trailing, re.IGNORECASE)
    if forbidden:
        raise ValueError(f"READ-ONLY GUARD: Forbidden keyword '{forbidden.group(1)}' detected in query.")
    return no_trailing


def detect_docker_db_container(repo_dir, explicit_container=None, explicit_service=None):
    candidates = []
    if explicit_container:
        candidates = [explicit_container]
    elif explicit_service:
        r = run_cmd(["docker", "compose", "ps", "-q", explicit_service], cwd=repo_dir)
        if r.returncode == 0 and r.stdout.strip():
            cid = r.stdout.strip().splitlines()[0]
            nr = run_cmd(["docker", "inspect", cid, "--format", "{{.Name}}"])
            if nr.returncode == 0 and nr.stdout.strip():
                candidates = [nr.stdout.strip().lstrip("/")]
    else:
        for fname in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"):
            if os.path.isfile(os.path.join(repo_dir, fname)):
                r = run_cmd(["docker", "compose", "ps", "--format", "{{.Name}}\t{{.Image}}"], cwd=repo_dir)
                if r.returncode == 0:
                    for line in r.stdout.splitlines():
                        parts = line.split("\t")
                        if len(parts) == 2 and any(k in parts[1].lower() for k in ("postgres", "mysql", "mariadb")):
                            candidates.append(parts[0].strip())
        if not candidates:
            slug = os.path.basename(os.path.abspath(repo_dir)).lower()
            r = run_cmd(["docker", "ps", "--format", "{{.Names}}\t{{.Image}}"])
            if r.returncode == 0:
                for line in r.stdout.splitlines():
                    parts = line.split("\t")
                    if len(parts) == 2 and slug in parts[0].lower() and any(k in parts[1].lower() for k in ("postgres", "mysql", "mariadb")):
                        candidates.append(parts[0].strip())

    for cname in candidates:
        ir = run_cmd(["docker", "inspect", cname, "--format", "{{.Config.Image}}|||{{json .Config.Env}}"])
        if ir.returncode != 0:
            continue
        raw_img, raw_env = ir.stdout.strip().split("|||", 1)
        env_map = {}
        try:
            for item in json.loads(raw_env):
                if "=" in item:
                    k, v = item.split("=", 1)
                    env_map[k] = v
        except Exception:
            pass
        img_l = raw_img.lower()
        engine = "postgres" if "postgres" in img_l else ("mysql" if ("mysql" in img_l or "mariadb" in img_l) else "unknown")
        return {"container": cname, "image": raw_img, "engine": engine, "env": env_map}
    return None


def analyze_postgres_plan_node(node, findings, depth=0):
    if not isinstance(node, dict):
        return
    ntype = node.get("Node Type", "")
    plan_rows = node.get("Plan Rows", 0) or 0
    actual_rows = node.get("Actual Rows", 0) or 0
    actual_loops = node.get("Actual Loops", 1) or 1
    total_actual = actual_rows * actual_loops
    shared_read = node.get("Shared Read Blocks", 0) or 0
    rel = node.get("Relation Name", "")

    # Only flag Seq Scan when table is meaningfully large (>= 500 actual rows)
    if ntype == "Seq Scan" and total_actual >= 500:
        findings.append({
            "severity": "WARN",
            "type": "LARGE_SEQ_SCAN",
            "message": f"Seq Scan on `{rel}` scanned {total_actual} rows (consider adding an index for filter predicate).",
        })
    # Row estimate drift > 10x (stale ANALYZE stats or poor cardinality estimate)
    if total_actual >= 200 and plan_rows > 0:
        ratio = max(total_actual / plan_rows, plan_rows / max(1, total_actual))
        if ratio >= 10.0:
            findings.append({
                "severity": "WARN",
                "type": "ROW_ESTIMATE_DRIFT",
                "message": f"Cardinality drift ({ratio:.1f}x) at `{ntype}` ({rel or 'expr'}): planned={plan_rows}, actual={total_actual}. Run ANALYZE or check predicate.",
            })
    # Sort spilling to disk
    sort_space_type = str(node.get("Sort Space Type", ""))
    if ntype == "Sort" and sort_space_type.lower() == "disk":
        findings.append({
            "severity": "HIGH",
            "type": "DISK_SORT_SPILL",
            "message": f"Sort spilled to disk ({node.get('Sort Space Used', '?')}kB) — add index matching ORDER BY or tune work_mem.",
        })
    # High disk block reads
    if shared_read >= 500:
        findings.append({
            "severity": "WARN",
            "type": "HIGH_DISK_READS",
            "message": f"High disk I/O at `{ntype}` ({rel}): {shared_read} shared blocks read from disk.",
        })
    # Nested loop explosion
    if ntype == "Nested Loop" and actual_loops >= 100 and total_actual >= 5000:
        findings.append({
            "severity": "HIGH",
            "type": "NESTED_LOOP_EXPLOSION",
            "message": f"Nested Loop executed {actual_loops} loops producing {total_actual} rows.",
        })

    for child in node.get("Plans", []) or []:
        analyze_postgres_plan_node(child, findings, depth + 1)


def sum_postgres_buffers(node):
    if not isinstance(node, dict):
        return 0, 0
    hits = int(node.get("Shared Hit Blocks", 0) or 0)
    reads = int(node.get("Shared Read Blocks", 0) or 0)
    for child in node.get("Plans", []) or []:
        ch, cr = sum_postgres_buffers(child)
        hits += ch
        reads += cr
    return hits, reads


def run_explain_postgres(sql_query, container_info=None, dsn=None, max_ms=200.0):
    wrapped = f"BEGIN READ ONLY; EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {sql_query}; ROLLBACK;"
    if container_info:
        env = container_info["env"]
        user = env.get("POSTGRES_USER", "postgres")
        db = env.get("POSTGRES_DB", user)
        cmd = ["docker", "exec", "-i", container_info["container"], "psql", "-X", "-t", "-A", "-v", "ON_ERROR_STOP=1", "-U", user, "-d", db]
    elif dsn:
        cmd = ["psql", dsn, "-X", "-t", "-A", "-v", "ON_ERROR_STOP=1"]
    else:
        return {"ok": False, "error": "No Postgres container or --dsn-env provided"}

    def exec_once():
        res = run_cmd(cmd, input_text=wrapped)
        if res.returncode != 0:
            return None, (res.stderr or res.stdout).strip()[:300]
        m = re.search(r"(\[\s*\{.*\}\s*\])", res.stdout, re.DOTALL)
        if not m:
            return None, f"Could not parse EXPLAIN JSON output: {res.stdout[:200]}"
        return json.loads(m.group(1))[0], None

    # 2-pass read-only probe (Cold/Pass1 -> Warm/Pass2) to expose DB buffer-pool cache bias
    doc1, err1 = exec_once()
    if err1:
        return {"ok": False, "error": err1}
    doc2, err2 = exec_once()
    if err2:
        doc2 = doc1

    cold_ms = round(float(doc1.get("Execution Time", 0.0)), 2)
    warm_ms = round(float(doc2.get("Execution Time", 0.0)), 2)
    plan_ms = round(float(doc2.get("Planning Time", 0.0)), 2)
    c_hits, c_reads = sum_postgres_buffers(doc1.get("Plan", {}))
    w_hits, w_reads = sum_postgres_buffers(doc2.get("Plan", {}))
    c_total = c_hits + c_reads
    w_total = w_hits + w_reads
    c_hit_pct = round((c_hits / c_total) * 100.0, 1) if c_total > 0 else 100.0
    w_hit_pct = round((w_hits / w_total) * 100.0, 1) if w_total > 0 else 100.0

    findings = []
    analyze_postgres_plan_node(doc1.get("Plan", {}), findings)
    if warm_ms > max_ms:
        findings.append({"severity": "HIGH", "type": "SLOW_QUERY", "message": f"Warm execution time {warm_ms}ms exceeded budget <={max_ms}ms (cold={cold_ms}ms)"})
    elif cold_ms > max_ms and cold_ms >= 3.0 * max(1.0, warm_ms) and c_reads > 0:
        findings.append({
            "severity": "WARN",
            "type": "COLD_TO_WARM_CACHE_BIAS",
            "message": f"Cold pass ({cold_ms}ms, {c_reads} disk reads) was >=3x slower than warm pass ({warm_ms}ms, {w_hit_pct}% buffer hit) — verify cold-cache prod impact.",
        })
    return {
        "ok": True,
        "engine": "postgres",
        "planning_ms": plan_ms,
        "execution_ms": warm_ms,
        "cold_execution_ms": cold_ms,
        "warm_execution_ms": warm_ms,
        "buffers": {
            "cold_shared_hit_blocks": c_hits,
            "cold_shared_read_blocks": c_reads,
            "cold_hit_ratio_pct": c_hit_pct,
            "warm_shared_hit_blocks": w_hits,
            "warm_shared_read_blocks": w_reads,
            "warm_hit_ratio_pct": w_hit_pct,
        },
        "findings": findings,
    }


def run_explain_mysql(sql_query, container_info, max_ms=200.0):
    env = container_info["env"]
    user = env.get("MYSQL_USER") or env.get("MARIADB_USER") or "root"
    pwd = env.get("MYSQL_PASSWORD") or env.get("MARIADB_PASSWORD") or env.get("MYSQL_ROOT_PASSWORD") or env.get("MARIADB_ROOT_PASSWORD") or ""
    db = env.get("MYSQL_DATABASE") or env.get("MARIADB_DATABASE") or ""
    # Pick mariadb or mysql client available inside container
    bin_name = "mariadb" if "mariadb" in container_info["image"].lower() else "mysql"
    docker_prefix = ["docker", "exec", "-i"]
    if pwd:
        docker_prefix += ["-e", f"MYSQL_PWD={pwd}"]
    docker_prefix.append(container_info["container"])

    inner_cmd = [bin_name, f"-u{user}"]
    if db:
        inner_cmd.append(db)
    inner_cmd += ["-N", "-s", "-e", f"EXPLAIN FORMAT=JSON {sql_query}"]

    t0 = time.perf_counter()
    res = run_cmd(docker_prefix + inner_cmd)
    if res.returncode != 0 and bin_name == "mariadb":
        inner_cmd[0] = "mysql"
        res = run_cmd(docker_prefix + inner_cmd)
    dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    if res.returncode != 0:
        return {"ok": False, "error": (res.stderr or res.stdout).strip()[:300]}

    findings = []
    raw_txt = res.stdout
    if '"using_filesort": true' in raw_txt.lower():
        findings.append({"severity": "WARN", "type": "MYSQL_FILESORT", "message": "MySQL plan uses `Using filesort` — check index on ORDER BY column."})
    if '"using_temporary_table": true' in raw_txt.lower() or '"temporary_table"' in raw_txt.lower():
        findings.append({"severity": "WARN", "type": "MYSQL_TEMP_TABLE", "message": "MySQL plan allocates a temporary table."})
    if '"access_type": "ALL"' in raw_txt:
        # Check rows examined if available
        rows_m = re.findall(r'"rows(?:_examined_per_scan)?":\s*(\d+)', raw_txt)
        max_rows = max((int(x) for x in rows_m), default=0)
        if max_rows >= 500:
            findings.append({"severity": "WARN", "type": "MYSQL_FULL_TABLE_SCAN", "message": f"Full table scan (`access_type: ALL`) examining ~{max_rows} rows."})
    if dt_ms > max_ms:
        findings.append({"severity": "HIGH", "type": "SLOW_QUERY", "message": f"EXPLAIN round-trip {dt_ms}ms exceeded budget <={max_ms}ms"})
    return {"ok": True, "engine": "mysql/mariadb", "roundtrip_ms": dt_ms, "findings": findings}


def run_explain_sqlite(sql_query, sqlite_path):
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        cur = conn.cursor()
        t0 = time.perf_counter()
        plan_rows = cur.execute(f"EXPLAIN QUERY PLAN {sql_query}").fetchall()
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        details = [str(r[-1]) for r in plan_rows]
        findings = []
        for d in details:
            if "SCAN " in d and "USING INDEX" not in d and "USING COVERING INDEX" not in d:
                findings.append({"severity": "WARN", "type": "SQLITE_TABLE_SCAN", "message": f"SQLite full table scan: `{d}`"})
            if "USE TEMP B-TREE" in d:
                findings.append({"severity": "WARN", "type": "SQLITE_TEMP_BTREE", "message": f"SQLite temp B-Tree sort/group: `{d}`"})
        return {"ok": True, "engine": "sqlite", "plan_ms": dt_ms, "plan": details, "findings": findings}
    finally:
        conn.close()


def check_db_live_health(container_info=None, dsn=None):
    findings = []
    if container_info and container_info["engine"] == "postgres":
        env = container_info["env"]
        user = env.get("POSTGRES_USER", "postgres")
        db = env.get("POSTGRES_DB", user)
        q = (
            "SELECT json_build_object("
            "'max_connections', current_setting('max_connections')::int, "
            "'active_connections', (SELECT count(*) FROM pg_stat_activity), "
            "'waiting_locks', (SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock'), "
            "'long_queries_gt5s', (SELECT count(*) FROM pg_stat_activity WHERE state = 'active' AND now() - query_start > interval '5 seconds')"
            ");"
        )
        res = run_cmd(["docker", "exec", "-i", container_info["container"], "psql", "-X", "-t", "-A", "-U", user, "-d", db, "-c", q])
        if res.returncode != 0:
            return {"ok": False, "error": res.stderr.strip()[:200]}
        metrics = json.loads(res.stdout.strip())
        ratio = metrics["active_connections"] / max(1, metrics["max_connections"])
        if ratio >= 0.8:
            findings.append({"severity": "HIGH", "type": "POOL_SATURATION", "message": f"Connection pool at {ratio*100:.0f}% ({metrics['active_connections']}/{metrics['max_connections']})"})
        if metrics["waiting_locks"] > 0:
            findings.append({"severity": "HIGH", "type": "LOCK_CONTENTION", "message": f"{metrics['waiting_locks']} session(s) currently blocked waiting on locks"})
        if metrics["long_queries_gt5s"] > 0:
            findings.append({"severity": "WARN", "type": "LONG_RUNNING_QUERIES", "message": f"{metrics['long_queries_gt5s']} active query(s) running >5s"})
        return {"ok": True, "engine": "postgres", "metrics": metrics, "findings": findings}

    if container_info and container_info["engine"] == "mysql":
        env = container_info["env"]
        user = env.get("MYSQL_USER") or env.get("MARIADB_USER") or "root"
        pwd = env.get("MYSQL_PASSWORD") or env.get("MARIADB_PASSWORD") or env.get("MYSQL_ROOT_PASSWORD") or env.get("MARIADB_ROOT_PASSWORD") or ""
        bin_name = "mariadb" if "mariadb" in container_info["image"].lower() else "mysql"
        docker_prefix = ["docker", "exec", "-i"]
        if pwd:
            docker_prefix += ["-e", f"MYSQL_PWD={pwd}"]
        docker_prefix.append(container_info["container"])
        inner = [bin_name, f"-u{user}", "-N", "-s", "-e", "SHOW STATUS LIKE 'Threads_connected'; SHOW VARIABLES LIKE 'max_connections';"]
        res = run_cmd(docker_prefix + inner)
        if res.returncode != 0 and bin_name == "mariadb":
            inner[0] = "mysql"
            res = run_cmd(docker_prefix + inner)
        if res.returncode != 0:
            return {"ok": False, "error": res.stderr.strip()[:200]}
        kv = dict(line.split("\t", 1) for line in res.stdout.splitlines() if "\t" in line)
        conn_cnt = int(kv.get("Threads_connected", 0))
        max_conn = int(kv.get("max_connections", 151))
        if conn_cnt / max(1, max_conn) >= 0.8:
            findings.append({"severity": "HIGH", "type": "POOL_SATURATION", "message": f"MySQL connections at {conn_cnt}/{max_conn}"})
        return {"ok": True, "engine": "mysql/mariadb", "metrics": {"active_connections": conn_cnt, "max_connections": max_conn}, "findings": findings}

    return {"ok": False, "error": "No supported live DB container detected for --db-health"}


def main():
    parser = argparse.ArgumentParser(description="Senior DB Migration Lock, Query Plan & Pool Health Auditor")
    parser.add_argument("--repo", default=".", help="Target repository directory")
    parser.add_argument("--migration-file", action="append", help="Explicit migration/schema file(s) to audit (default: scans git diff)")
    parser.add_argument("--explain", help="Read-only SELECT/WITH SQL query to run EXPLAIN (ANALYZE, BUFFERS)")
    parser.add_argument("--docker-container", help="Explicit Docker DB container name")
    parser.add_argument("--docker-service", help="Docker Compose DB service name")
    parser.add_argument("--dsn-env", help="Environment variable holding Postgres DSN (e.g. DATABASE_URL)")
    parser.add_argument("--sqlite", help="Path to SQLite database file (opened read-only)")
    parser.add_argument("--max-query-ms", type=float, default=200.0, help="Max query execution time threshold in ms (default: 200)")
    parser.add_argument("--db-health", action="store_true", help="Inspect live DB connection pool & lock waits (read-only)")
    parser.add_argument("--output", help="Path to write db_receipt.json")
    args = parser.parse_args()

    repo_dir = os.path.abspath(args.repo)
    report = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "repo": repo_dir,
        "migrations": audit_migrations_in_diff(repo_dir, args.migration_file),
        "explain": None,
        "db_health": None,
    }

    container_info = None
    if args.explain or args.db_health:
        if not args.sqlite:
            container_info = detect_docker_db_container(repo_dir, args.docker_container, args.docker_service)

    if args.explain:
        try:
            safe_sql = assert_read_only_sql(args.explain)
        except ValueError as ve:
            print(f"[BLOCKED] {ve}", file=sys.stderr)
            sys.exit(2)

        dsn = os.environ.get(args.dsn_env) if args.dsn_env else None
        if args.sqlite:
            report["explain"] = run_explain_sqlite(safe_sql, args.sqlite)
        elif container_info and container_info["engine"] == "postgres":
            report["explain"] = run_explain_postgres(safe_sql, container_info=container_info, max_ms=args.max_query_ms)
        elif container_info and container_info["engine"] == "mysql":
            report["explain"] = run_explain_mysql(safe_sql, container_info=container_info, max_ms=args.max_query_ms)
        elif dsn:
            report["explain"] = run_explain_postgres(safe_sql, dsn=dsn, max_ms=args.max_query_ms)
        else:
            report["explain"] = {"ok": False, "error": "No DB target found (pass --docker-container, --docker-service, --dsn-env, or --sqlite)"}

    if args.db_health:
        report["db_health"] = check_db_live_health(container_info=container_info, dsn=os.environ.get(args.dsn_env) if args.dsn_env else None)

    all_findings = list(report["migrations"]["findings"])
    if report["explain"] and report["explain"].get("ok"):
        all_findings.extend(report["explain"].get("findings", []))
    elif report["explain"] and not report["explain"].get("ok"):
        all_findings.append({"severity": "HIGH", "type": "EXPLAIN_FAILED", "message": report["explain"].get("error", "EXPLAIN failed")})
    if report["db_health"] and report["db_health"].get("ok"):
        all_findings.extend(report["db_health"].get("findings", []))

    has_blocking = any(f.get("severity") in ("CRITICAL", "HIGH") for f in all_findings)
    verdict = "FAIL" if has_blocking else ("PASS_WITH_WARNINGS" if all_findings else "PASS")
    report["verdict"] = verdict

    print(f"=== DATABASE SAFETY & QUERY PLAN AUDIT: [{verdict}] ===")
    print(f"Migrations Scanned: {len(report['migrations']['scanned_files'])} file(s) | Migration Findings: {len(report['migrations']['findings'])}")
    if container_info:
        print(f"Docker DB Target  : {container_info['container']} ({container_info['image']})")
    if report["explain"]:
        ex = report["explain"]
        if ex.get("ok"):
            extra = ""
            if "cold_execution_ms" in ex:
                buf = ex.get("buffers", {})
                extra = f" (cold={ex['cold_execution_ms']}ms, warm={ex['warm_execution_ms']}ms, hit_ratio={buf.get('warm_hit_ratio_pct', 100)}%, cold_reads={buf.get('cold_shared_read_blocks', 0)})"
            print(f"Query Plan ({ex['engine']}): exec={ex.get('execution_ms', ex.get('roundtrip_ms', ex.get('plan_ms')))}ms{extra} | findings={len(ex['findings'])}")
        else:
            print(f"Query Plan Error  : {ex.get('error')}")
    if report["db_health"] and report["db_health"].get("ok"):
        print(f"Live DB Health    : {report['db_health']['metrics']}")
    for f in all_findings:
        loc = f" ({f['file']}:{f['line']})" if "file" in f else ""
        print(f"  [{f['severity']}] {f.get('rule') or f.get('type')}{loc}: {f['message']}")

    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
        print(f"\nReceipt saved to: {args.output}")

    sys.exit(1 if has_blocking else 0)


if __name__ == "__main__":
    main()

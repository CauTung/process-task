#!/usr/bin/env python3
# ==============================================================================
# pt.py - Unified CLI Orchestrator for process-task
# Part of process-task skill (Antigravity Customization)
# Commands:
#   pt.py init <TASK_ID_OR_PATH> [--repo DIR] [--epic] [--et-only] [--json]
#   pt.py preflight <TASK_ID_OR_PATH> [--repo DIR] [--branch BRANCH] [--base BASE]
#   pt.py feedback <TASK_ID_OR_PATH> [--resolve ID|all] [--bucket BUCKET] [--round N] [--json]
#   pt.py check-local <TASK_ID_OR_PATH> [--repo DIR]
#   pt.py check-ui <TASK_ID_OR_PATH> <URL> [OPTIONS]
#   pt.py check-perf <TASK_ID_OR_PATH> [OPTIONS]
#   pt.py check-api <TASK_ID_OR_PATH> --url <URL> [OPTIONS]
#   pt.py check-db <TASK_ID_OR_PATH> [OPTIONS]
#   pt.py handover <TASK_ID_OR_PATH> [--out FILE] [--dry-run]
#   pt.py restore <TASK_ID_OR_PATH> [--repo DIR] [--force]
#   pt.py stats [--days N] [--json]
#   pt.py doctor [--json]
# ==============================================================================

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from urllib.parse import parse_qs, urlparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))


def _read_text(path, errors=None, limit=None):
    kwargs = {"encoding": "utf-8"}
    if errors is not None:
        kwargs["errors"] = errors
    with open(path, "r", **kwargs) as f:
        return f.read() if limit is None else f.read(limit)


def resolve_bash():
    """Return a cross-platform bash path, preferring Git Bash on Windows over WSL bash.exe."""
    override = os.environ.get("PT_BASH_BIN", "").strip()
    if override and os.path.exists(override):
        return override
    if os.name == "nt":
        candidates = []
        for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
            root = os.environ.get(env_key, "")
            if root:
                candidates.extend([
                    os.path.join(root, "Git", "bin", "bash.exe"),
                    os.path.join(root, "Git", "usr", "bin", "bash.exe"),
                ])
        local_app = os.environ.get("LocalAppData", "")
        if local_app:
            candidates.extend([
                os.path.join(local_app, "Programs", "Git", "bin", "bash.exe"),
                os.path.join(local_app, "Programs", "Git", "usr", "bin", "bash.exe"),
            ])
        for cand in candidates:
            if os.path.isfile(cand):
                return cand
    return shutil.which("bash") or "bash"


def load_local_config():
    """Load optional machine-local overrides (PT_LOCAL_CONFIG, gitignored config/local.json, or ~/.config/process-task/local.json)."""
    candidates = []
    env_cfg = os.environ.get("PT_LOCAL_CONFIG", "").strip()
    if env_cfg:
        candidates.append(os.path.expanduser(env_cfg))
    candidates.extend([
        os.path.join(SKILL_ROOT, "config", "local.json"),
        os.path.expanduser("~/.config/process-task/local.json"),
    ])
    for cand in candidates:
        if os.path.isfile(cand):
            try:
                data = json.loads(_read_text(cand))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
    return {}


_LOCAL_CFG = load_local_config()
ARCHIVE_ROOT = os.path.expanduser(
    os.environ.get("PT_ARCHIVE_DIR") or _LOCAL_CFG.get("archive_dir") or "~/.gemini/task-archive"
)


def get_workspaces_roots():
    """Return optional workspace root directories for cross-repo task resolution (env -> local.json -> parent of cwd)."""
    roots = []
    env_roots = os.environ.get("PT_WORKSPACES_ROOT", "").strip()
    if env_roots:
        for p in env_roots.split(os.pathsep):
            p = os.path.expanduser(p.strip())
            if p and os.path.isdir(p) and p not in roots:
                roots.append(p)
    for p in (_LOCAL_CFG.get("workspaces_roots") or []):
        p = os.path.expanduser(str(p).strip())
        if p and os.path.isdir(p) and p not in roots:
            roots.append(p)
    parent = os.path.dirname(os.getcwd())
    if parent and os.path.isdir(parent) and parent not in roots:
        roots.append(parent)
    return roots


def script_path(*parts):
    return os.path.join(SKILL_ROOT, "scripts", *parts)


def resolve_task_dir(target, repo_hint=None, allow_create=False):
    raw = target.rstrip("/\\")
    if os.path.isdir(raw):
        return os.path.abspath(raw)

    roots = []
    if repo_hint:
        roots.append(os.path.abspath(repo_hint))
    cwd = os.getcwd()
    if cwd not in roots:
        roots.append(cwd)

    # Search direct tasks/<TASK_ID> and subtasks under candidate roots
    for r in roots:
        direct = os.path.join(r, "tasks", raw)
        if os.path.isdir(direct):
            return os.path.abspath(direct)
        for pattern in (
            os.path.join(r, "tasks", f"{raw}*"),
            os.path.join(r, "tasks", "*", "subtasks", f"{raw}*"),
        ):
            matches = sorted(p for p in glob.glob(pattern) if os.path.isdir(p))
            if matches:
                return os.path.abspath(matches[0])

        # ClickUp ID resolution in 00_clickup_ticket.md or raw_data*.json
        for ticket in glob.glob(os.path.join(r, "tasks", "*", "00_clickup_ticket.md")):
            try:
                txt = _read_text(ticket, errors="ignore")
                if raw in txt:
                    return os.path.abspath(os.path.dirname(ticket))
            except Exception:
                pass

    # Fallback scan across configured workspaces roots (PT_WORKSPACES_ROOT / config/local.json / parent of cwd)
    for ws_root in get_workspaces_roots():
        for m in sorted(glob.glob(os.path.join(ws_root, "*", "tasks", raw))):
            if os.path.isdir(m):
                return os.path.abspath(m)

    if allow_create:
        base = os.path.abspath(repo_hint) if repo_hint else cwd
        if os.path.basename(base) == "tasks":
            return os.path.join(base, raw)
        if raw.startswith("tasks/"):
            return os.path.abspath(os.path.join(base, raw))
        return os.path.join(base, "tasks", raw)

    return os.path.abspath(raw)


def infer_repo_dir(task_dir, explicit_repo=None):
    if explicit_repo:
        return os.path.abspath(explicit_repo)
    norm = os.path.abspath(task_dir)
    parts = norm.split(os.sep)
    if "tasks" in parts:
        idx = len(parts) - 1 - parts[::-1].index("tasks")
        if idx > 0:
            return os.sep.join(parts[:idx]) or "/"
    return os.getcwd()


def resolve_repo_dirs(task_dir, explicit_repo=None):
    """Resolve target git repo(s) for single-repo or multi-repo workspaces."""
    if explicit_repo:
        return [os.path.abspath(explicit_repo)]
    base_root = infer_repo_dir(task_dir, None)
    if os.path.isdir(os.path.join(base_root, ".git")):
        return [base_root]

    try:
        subrepos = sorted(
            os.path.join(base_root, d)
            for d in os.listdir(base_root)
            if not d.startswith(".") and os.path.isdir(os.path.join(base_root, d, ".git"))
        )
    except Exception:
        subrepos = []
    if not subrepos:
        return [base_root]

    task_id = os.path.basename(os.path.abspath(task_dir))
    active = []
    for sr in subrepos:
        br = run_cmd(["git", "-C", sr, "branch", "--show-current"])
        st = run_cmd(["git", "-C", sr, "status", "--porcelain"])
        has_real_dirty = any(
            line[3:].strip() and not any(line[3:].strip().startswith(p) for p in ("tasks/", ".browser", ".agents/", ".gemini/"))
            for line in st.stdout.splitlines() if line.strip()
        )
        if (br.returncode == 0 and br.stdout.strip() == task_id) or has_real_dirty:
            active.append(sr)
    if active:
        return active

    # Fallback: read Target Project/Folder & declared subrepo paths from 01/02
    hinted = []
    doc_text = ""
    for fn in ("01_requirement.md", "02_analysis_and_estimation.md"):
        fp = os.path.join(task_dir, fn)
        if os.path.isfile(fp):
            try:
                doc_text += _read_text(fp, errors="ignore") + "\n"
            except Exception:
                pass
    for sr in subrepos:
        name = os.path.basename(sr)
        if re.search(rf"(?:Target Project/Folder\*{0,2}\s*:\s*`?|/|`){re.escape(name)}(?:/|`|\b)", doc_text):
            hinted.append(sr)
    if hinted:
        return hinted

    return [base_root]


def run_cmd(cmd, cwd=None, check=False, env=None):
    subprocess_env = dict(os.environ if env is None else env)
    subprocess_env.setdefault("PYTHON_BIN", sys.executable)
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=subprocess_env,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=check,
    )


def get_archive_dir(repo_dir, task_dir):
    # Always anchor archive key to workspace root owning tasks/ so subrepo --repo flags don't split archives
    ws_root = infer_repo_dir(task_dir, None)
    repo_abs = os.path.abspath(ws_root if os.path.isdir(os.path.join(ws_root, "tasks")) else repo_dir)
    task_abs = os.path.abspath(task_dir)
    repo_slug = os.path.basename(repo_abs) or "default"
    tasks_base = os.path.join(repo_abs, "tasks")
    try:
        rel = os.path.relpath(task_abs, tasks_base)
        if rel.startswith(".."):
            rel = os.path.basename(task_abs)
    except Exception:
        rel = os.path.basename(task_abs)
    return os.path.join(ARCHIVE_ROOT, repo_slug, rel)


def mirror_task_to_archive(task_dir, repo_dir):
    """Fast incremental one-way backup of tasks/<TASK_ID>/ to ~/.gemini/task-archive/<repo>/<TASK_ID>/."""
    if os.environ.get("PT_DISABLE_ARCHIVE") == "1" or not os.path.isdir(task_dir):
        return None
    try:
        dst_root = get_archive_dir(repo_dir, task_dir)
        copied = 0
        for root, dirs, files in os.walk(task_dir):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules")]
            rel_root = os.path.relpath(root, task_dir)
            dst_dir = dst_root if rel_root == "." else os.path.join(dst_root, rel_root)
            os.makedirs(dst_dir, exist_ok=True)
            for fname in files:
                if fname == ".DS_Store":
                    continue
                src_f = os.path.join(root, fname)
                dst_f = os.path.join(dst_dir, fname)
                if not os.path.isfile(src_f):
                    continue
                try:
                    s_st = os.stat(src_f)
                    if os.path.exists(dst_f):
                        d_st = os.stat(dst_f)
                        if d_st.st_size == s_st.st_size and int(d_st.st_mtime) == int(s_st.st_mtime):
                            continue
                    shutil.copy2(src_f, dst_f)
                    copied += 1
                except Exception:
                    pass
        return {"archive_dir": dst_root, "copied": copied}
    except Exception:
        return None


def migrate_legacy_probes_dir(task_dir):
    """Temporary migration: move legacy evidence/probes/* into evidence/.probes/ and remove evidence/probes/."""
    legacy_dir = os.path.join(task_dir, "evidence", "probes")
    if not os.path.isdir(legacy_dir):
        return 0
    target_dir = os.path.join(task_dir, "evidence", ".probes")
    moved = 0
    try:
        os.makedirs(target_dir, exist_ok=True)
        for root, _, files in os.walk(legacy_dir):
            rel_root = os.path.relpath(root, legacy_dir)
            dst_sub = target_dir if rel_root == "." else os.path.join(target_dir, rel_root)
            os.makedirs(dst_sub, exist_ok=True)
            for fn in files:
                src_f = os.path.join(root, fn)
                dst_f = os.path.join(dst_sub, fn)
                if not os.path.exists(dst_f):
                    shutil.move(src_f, dst_f)
                    moved += 1
                else:
                    try:
                        if os.path.getmtime(src_f) > os.path.getmtime(dst_f):
                            shutil.move(src_f, dst_f)
                            moved += 1
                        else:
                            os.remove(src_f)
                    except OSError:
                        pass
        shutil.rmtree(legacy_dir, ignore_errors=True)
    except Exception:
        pass
    return moved


def get_probes_dir(task_dir):
    migrate_legacy_probes_dir(task_dir)
    return os.path.join(task_dir, "evidence", ".probes")


def get_attempts_dir(repo_dir, task_dir):
    return os.path.join(get_archive_dir(repo_dir, task_dir), "attempts")


def ensure_workspace_search_hygiene(repo_dir):
    """Ignore noisy task evidence & raw ticket dumps in rg without dirtying git status."""
    if not repo_dir or not os.path.isdir(repo_dir):
        return None
    patterns = ("tasks/*/evidence/", "tasks/*/raw_data*.json")
    header = "# process-task search hygiene (auto-managed; keeps 01/02/03 searchable)"
    git_marker = os.path.join(repo_dir, ".git")
    target = None
    if os.path.exists(git_marker):
        res = run_cmd(["git", "-C", repo_dir, "rev-parse", "--git-path", "info/exclude"])
        if res.returncode == 0 and res.stdout.strip():
            raw = res.stdout.strip()
            target = raw if os.path.isabs(raw) else os.path.join(repo_dir, raw)
        elif os.path.isdir(git_marker):
            target = os.path.join(git_marker, "info", "exclude")
    else:
        target = os.path.join(repo_dir, ".ignore")
    if not target:
        return None
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        existing = _read_text(target, errors="ignore") if os.path.exists(target) else ""
        lines = {l.strip() for l in existing.splitlines()}
        missing = [p for p in patterns if p not in lines]
        if missing:
            prefix = "" if (not existing or existing.endswith("\n")) else "\n"
            block = prefix + ("" if header in lines else header + "\n") + "\n".join(missing) + "\n"
            with open(target, "a", encoding="utf-8") as f:
                f.write(block)
        return target
    except Exception:
        return None


def prune_workspace_attempts(task_dir, repo_dir):
    """Archive and remove any workspace evidence/attempts/ source-file copies."""
    ws_attempts = os.path.join(task_dir, "evidence", "attempts")
    if not os.path.isdir(ws_attempts):
        return 0
    archived = 0
    dst_root = None if os.environ.get("PT_DISABLE_ARCHIVE") == "1" else get_attempts_dir(repo_dir, task_dir)
    for root, _, files in os.walk(ws_attempts):
        rel_root = os.path.relpath(root, ws_attempts)
        for fn in files:
            if fn == ".DS_Store":
                continue
            src_f = os.path.join(root, fn)
            archived += 1
            if dst_root:
                try:
                    dst_dir = dst_root if rel_root == "." else os.path.join(dst_root, rel_root)
                    os.makedirs(dst_dir, exist_ok=True)
                    shutil.copy2(src_f, os.path.join(dst_dir, fn))
                except Exception:
                    pass
    try:
        shutil.rmtree(ws_attempts)
    except Exception:
        pass
    return archived


def scan_workspace_repos_drift(workspace_root):
    """Read-only multi-repo drift scan: branch, dirty count, and unmerged staging/dev commits vs main/master."""
    if not workspace_root or not os.path.isdir(workspace_root):
        return []
    skip = {"tasks", ".browser", "worktrees", ".worktrees", "backups", "node_modules", "tmp", "output", ".git"}
    repos = []
    try:
        entries = sorted(os.listdir(workspace_root))
    except OSError:
        return []
    for name in entries:
        if name in skip or name.startswith("."):
            continue
        p = os.path.join(workspace_root, name)
        if os.path.isdir(p) and os.path.exists(os.path.join(p, ".git")):
            repos.append((name, p))
    if len(repos) < 2:
        return []
    out = []
    for name, p in repos:
        br = run_cmd(["git", "-C", p, "rev-parse", "--abbrev-ref", "HEAD"])
        branch = br.stdout.strip() if br.returncode == 0 else "?"
        st = run_cmd(["git", "-C", p, "status", "--porcelain"])
        dirty = len([l for l in st.stdout.splitlines() if l.strip()]) if st.returncode == 0 else 0
        # Detect unmerged staging/development commits relative to main/master
        base_ref = None
        for cand in ("origin/main", "origin/master", "main", "master"):
            if run_cmd(["git", "-C", p, "rev-parse", "--verify", "--quiet", cand]).returncode == 0:
                base_ref = cand
                break
        unmerged = []
        if base_ref:
            for stg in ("origin/staging", "origin/development"):
                if run_cmd(["git", "-C", p, "rev-parse", "--verify", "--quiet", stg]).returncode == 0:
                    cnt = run_cmd(["git", "-C", p, "rev-list", "--count", f"{base_ref}..{stg}"])
                    if cnt.returncode == 0 and cnt.stdout.strip().isdigit() and int(cnt.stdout.strip()) > 0:
                        unmerged.append(f"{stg.split('/')[-1]}+{cnt.stdout.strip()}")
        out.append({"repo": name, "branch": branch, "dirty": dirty, "unmerged_staging": unmerged})
    return out


def _parse_verdict_from_03_text(txt03):
    if not txt03:
        return ""
    overall_v = ""
    fallback_v = ""
    in_code = False
    for line in txt03.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = re.match(
            r"^\s*(?:[-*>#]+\s*)?(?:\*{1,2})?(?:Overall\s+(?:Epic\s+)?)?Verdict(?:\*{1,2})?\s*:\s*(.+)$",
            line,
            re.IGNORECASE,
        )
        if not m and "VERDICT:" in line.upper():
            m = re.search(r"\bVERDICT:\s*([^\n]+)", line, re.IGNORECASE)
        if m:
            val = m.group(1).strip()
            for _ in range(2):
                if val.startswith("**") and val.endswith("**") and len(val) > 4:
                    val = val[2:-2].strip()
                if val.startswith("`") and val.endswith("`") and len(val) > 2:
                    val = val[1:-1].strip()
            val = re.sub(r"^VERDICT:\s*", "", val, flags=re.IGNORECASE).strip()
            if val:
                if re.search(r"\boverall\s+(?:epic\s+)?verdict\b", line, re.IGNORECASE) and not overall_v:
                    overall_v = val
                fallback_v = val
    return overall_v or fallback_v


def _extract_task_index_row(task_path):
    """Extract compact Walk-Test metadata for tasks/_index.md purely from disk."""
    tid = os.path.basename(task_path)
    p01 = os.path.join(task_path, "01_requirement.md")
    p02 = os.path.join(task_path, "02_analysis_and_estimation.md")
    p03 = os.path.join(task_path, "03_verification_and_handover.md")

    txt01 = _read_text(p01, errors="ignore")[:3000] if os.path.isfile(p01) else ""
    txt02 = _read_text(p02, errors="ignore")[:6000] if os.path.isfile(p02) else ""
    txt03 = _read_text(p03, errors="ignore")[:3000] if os.path.isfile(p03) else ""

    status = "INIT"
    m_st = re.search(r"^\s*[-*]?\s*\*{0,2}(?:Status|Trạng thái)\*{0,2}\s*:\s*([^\n]+)", txt01, re.IGNORECASE | re.MULTILINE)
    if m_st:
        cand_st = m_st.group(1).strip().strip("`*").strip()
        if cand_st and not cand_st.startswith(("[", "<")):
            status = cand_st

    verdict = _parse_verdict_from_03_text(txt03)

    branch = "-"
    for txt in (txt03, txt02):
        m_br = re.search(r"^\s*[-*]?\s*\*{0,2}(?:Feature Branch|Expected Branch|Target Branch|Branch)\*{0,2}\s*:\s*`?([^`\n(]+)`?", txt, re.IGNORECASE | re.MULTILINE)
        if m_br:
            cand = m_br.group(1).strip().strip("`")
            if cand and not cand.startswith("<"):
                branch = cand
                break

    affected = []
    if txt02:
        # Prefer paths inside Section 2 / Affected Files block, else scan top of 02
        m_aff = re.search(r"(?:##\s*2\.|Affected Files|Modified Files|Files to Modify)(.*?)(?=\n##\s|\Z)", txt02, re.IGNORECASE | re.DOTALL)
        scan_area = m_aff.group(1) if m_aff else txt02
        for fp in re.findall(r"`([A-Za-z0-9_.\-/]+\.[A-Za-z0-9]{1,8})`", scan_area):
            if fp.startswith(("tasks/", "evidence/", "http", "path/to/")) or fp.endswith((".md", ".png", ".jpg")):
                continue
            if fp not in affected:
                affected.append(fp)
            if len(affected) >= 4:
                break

    next_action = ""
    m_na = re.search(r"^\s*[-*]?\s*\*{0,2}Next Action\*{0,2}\s*:\s*([^\n]+)", txt03, re.IGNORECASE | re.MULTILINE)
    if m_na:
        cand_na = m_na.group(1).strip().strip("`").strip()
        if cand_na and not cand_na.startswith("<"):
            next_action = cand_na
    if not next_action:
        v_up = verdict.upper()
        st_up = status.upper()
        if not txt01:
            next_action = "Draft 01 + 02 -> HARD-GATE"
        elif not txt02:
            next_action = "Draft 02 -> HARD-GATE"
        elif "READY / PASS" in v_up or "COMPLETED" in st_up:
            next_action = "Done / Handover ready"
        elif "PRE-CHECK PASS" in v_up:
            next_action = "Merge PR & verify remote"
        elif not txt03 or "NOT STARTED" in v_up:
            next_action = "Approve 02 -> Code -> check-local"
        else:
            next_action = "Resolve open ACs in 03 & re-verify"

    mtime = max(
        [os.path.getmtime(p) for p in (p01, p02, p03) if os.path.isfile(p)] or [os.path.getmtime(task_path)]
    )
    return {
        "tid": tid,
        "status": (status if status != "INIT" or not verdict else verdict)[:32],
        "branch": branch[:32],
        "files": ", ".join(f"`{f}`" for f in affected) if affected else "-",
        "next_action": next_action[:60],
        "mtime": mtime,
    }


def rebuild_tasks_index(tasks_root, max_rows=30):
    """Auto-generate tasks/_index.md (never hand-edited) for 1-read collision & cold-start status."""
    if not tasks_root or not os.path.isdir(tasks_root):
        return None
    if os.path.basename(os.path.normpath(tasks_root)) != "tasks":
        return None

    rows = []
    for entry in os.listdir(tasks_root):
        if entry.startswith(".") or entry in ("CONSTRAINTS.md", "_index.md", "subtasks"):
            continue
        full = os.path.join(tasks_root, entry)
        if os.path.isdir(full):
            try:
                rows.append(_extract_task_index_row(full))
            except Exception:
                pass

    rows.sort(key=lambda r: (-r["mtime"], r["tid"]))
    shown = rows[:max_rows]
    lines = [
        "# Active Tasks Index",
        "<!-- Auto-generated by pt.py — do not hand-edit. Read this file first for parallel-tab collision & cold-start state. -->",
        "",
        "| Task | Status | Branch | Affected Files | Next Action |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for r in shown:
        safe_st = r["status"].replace("|", "/")
        safe_br = r["branch"].replace("|", "/")
        safe_fl = r["files"].replace("|", "/")
        safe_na = r["next_action"].replace("|", "/")
        lines.append(f"| `{r['tid']}` | {safe_st} | `{safe_br}` | {safe_fl} | {safe_na} |")
    if len(rows) > max_rows:
        lines.append(f"\n*Showing {max_rows} most recent of {len(rows)} tasks.*")

    index_path = os.path.join(tasks_root, "_index.md")
    try:
        with open(index_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return index_path
    except Exception:
        return None


def cmd_init(args):
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo, allow_create=True)
    repo_dir = infer_repo_dir(task_dir, args.repo)
    migrate_legacy_probes_dir(task_dir)

    # Check if an archive exists before scaffolding an empty/missing task dir
    archive_dir = get_archive_dir(repo_dir, task_dir)
    pre_existing_docs = [
        f for f in ("01_requirement.md", "02_analysis_and_estimation.md", "03_verification_and_handover.md")
        if os.path.isfile(os.path.join(task_dir, f))
    ]
    archive_available = (
        not pre_existing_docs
        and os.path.isdir(archive_dir)
        and any(os.path.isfile(os.path.join(archive_dir, f)) for f in ("01_requirement.md", "02_analysis_and_estimation.md", "03_verification_and_handover.md"))
    )

    scaffold_cmd = [resolve_bash(), script_path("governance", "scaffold_task.sh"), task_dir]
    if args.epic:
        scaffold_cmd.append("--epic")
    if args.et_only:
        scaffold_cmd.append("--et-only")
    sc_res = run_cmd(scaffold_cmd)
    hygiene_file = ensure_workspace_search_hygiene(repo_dir)

    tc_res = run_cmd([sys.executable, script_path("governance", "detect_toolchain.py"), repo_dir, "--json"])
    toolchain = {}
    if tc_res.returncode == 0 and tc_res.stdout.strip():
        try:
            toolchain = json.loads(tc_res.stdout)
        except Exception:
            toolchain = {"raw": tc_res.stdout.strip()}

    # Pending feedback summary
    ledger_path = os.path.join(task_dir, "evidence", "sync", "feedback_ledger.json")
    pending_items = []
    if os.path.exists(ledger_path):
        try:
            ledger = json.loads(_read_text(ledger_path))
            pending_items = [i for i in ledger.get("items", []) if i.get("status") == "pending"]
        except Exception:
            pass

    existing_docs = sorted(
        f for f in os.listdir(task_dir)
        if os.path.isfile(os.path.join(task_dir, f)) and f.endswith(".md")
    ) if os.path.isdir(task_dir) else []

    has_agents = any(os.path.exists(os.path.join(repo_dir, f)) for f in ("AGENTS.md", "CLAUDE.md", ".gemini.md"))
    has_constraints = os.path.exists(os.path.join(repo_dir, "tasks", "CONSTRAINTS.md"))
    has_browser = os.path.exists(os.path.join(repo_dir, ".browser", "bin", "chrome.sh"))
    tasks_index = rebuild_tasks_index(os.path.dirname(task_dir))
    task_row = _extract_task_index_row(task_dir) if os.path.isdir(task_dir) else {}

    summary = {
        "task_dir": task_dir,
        "repo_dir": repo_dir,
        "mode": "et-only" if args.et_only else ("epic" if args.epic else "standard"),
        "docs_present": existing_docs,
        "pending_feedback_count": len(pending_items),
        "has_agents_md": has_agents,
        "has_constraints_md": has_constraints,
        "has_repo_browser_session": has_browser,
        "search_hygiene_file": hygiene_file,
        "tasks_index": tasks_index,
        "next_action": task_row.get("next_action", ""),
        "attempts_dir": get_attempts_dir(repo_dir, task_dir),
        "toolchain": toolchain,
    }

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(f"=== PROCESS-TASK INIT ({summary['mode'].upper()}) ===")
        print(f"Task Dir      : {task_dir}")
        print(f"Repo Dir      : {repo_dir}")
        print(f"Context Files : AGENTS.md={has_agents} | CONSTRAINTS.md={has_constraints} | .browser={has_browser}")
        print(f"Docs Present  : {', '.join(existing_docs) or 'None'}")
        if task_row.get("next_action"):
            print(f"Next Action   : {task_row['next_action']}")
        if tasks_index:
            print(f"Tasks Index   : {tasks_index}")
        print(f"Pending FB    : {len(pending_items)} item(s) in feedback_ledger.json")
        if toolchain:
            arch = toolchain.get("deployment_archetype") or toolchain.get("archetype") or "n/a"
            print(f"Toolchain     : {toolchain.get('framework', 'unknown')} | {toolchain.get('package_manager', 'n/a')} | archetype={arch}")
            t1 = toolchain.get("tier1_commands") or {}
            b_cmd = t1.get("build") or toolchain.get("build_command")
            l_cmd = t1.get("lint") or toolchain.get("lint_command")
            t_cmd = t1.get("test") or toolchain.get("test_command")
            if b_cmd or l_cmd or t_cmd:
                print(f"Commands      : build=`{b_cmd}` lint=`{l_cmd}` test=`{t_cmd}`")
            sub = toolchain.get("subprojects") or {}
            if sub:
                print(f"Subprojects   : {', '.join(sorted(sub.keys()))}")
        if archive_available:
            print(f"[Archive Notice] Backup found at {archive_dir}. Run `\"{sys.executable}\" \"{script_path('pt.py')}\" restore {args.task} --repo {repo_dir} --force` to recover prior docs/evidence.")
        ws_drift = scan_workspace_repos_drift(repo_dir)
        if ws_drift:
            print("Multi-Repo Drift Map:")
            for r in ws_drift:
                unm = f" | unmerged={','.join(r['unmerged_staging'])}" if r["unmerged_staging"] else ""
                print(f"  - {r['repo']}: branch={r['branch']} | dirty={r['dirty']}{unm}")
        if sc_res.stdout.strip():
            print("\n" + sc_res.stdout.strip())
    if not archive_available:
        mirror_task_to_archive(task_dir, repo_dir)
    return 0 if sc_res.returncode == 0 else sc_res.returncode


def ensure_verification_doc(task_dir):
    """Lazily create 03_verification_and_handover.md on Phase C entry if missing."""
    p03 = os.path.join(task_dir, "03_verification_and_handover.md")
    if os.path.isfile(p03):
        return False
    is_epic = os.path.isdir(os.path.join(task_dir, "subtasks"))
    tpl_name = "template_03_epic_verification.md" if is_epic else "template_03_verification.md"
    tpl_path = os.path.join(SKILL_ROOT, "resources", "templates", "canonical", tpl_name)
    if not os.path.isfile(tpl_path):
        return False
    shutil.copy2(tpl_path, p03)
    print(f"[Phase C] Created {p03} from {tpl_name}")
    return True


def resolve_pr_review_root():
    """Locate optional sibling/installed `pr-code-review` skill for zero-network static parity scan."""
    env_val = (os.environ.get("PT_PR_REVIEW_ROOT") or "").strip()
    local_cfg = load_local_config()
    cfg_val = str(local_cfg.get("pr_review_root") or "").strip()
    home = os.path.expanduser("~")
    candidates = [
        os.path.expandvars(os.path.expanduser(env_val)) if env_val else "",
        os.path.expandvars(os.path.expanduser(cfg_val)) if cfg_val else "",
        os.path.join(os.path.dirname(SKILL_ROOT), "pr-code-review"),
        os.path.join(home, ".gemini", "config", "skills", "pr-code-review"),
        os.path.join(home, ".gemini", "skills", "pr-code-review"),
        os.path.join(home, ".claude", "skills", "pr-code-review"),
        os.path.join(home, ".codex", "skills", "pr-code-review"),
        os.path.join(home, ".agents", "skills", "pr-code-review"),
    ]
    for cand in candidates:
        if cand and os.path.isfile(os.path.join(cand, "scripts", "diff_risk_audit.py")):
            return os.path.abspath(cand)
    return None


def resolve_base_ref(task_dir, repo_dir):
    """Resolve base git ref for diff parity: `02` Base Branch first, then origin/HEAD & standard defaults."""
    if not os.path.exists(os.path.join(repo_dir, ".git")):
        return ""
    candidates = []
    plan_path = os.path.join(task_dir, "02_analysis_and_estimation.md")
    if os.path.isfile(plan_path):
        try:
            with open(plan_path, encoding="utf-8", errors="ignore") as fh:
                text = fh.read()
            m = re.search(r"^\s*-\s*\*\*Base Branch\*\*\s*:\s*`?([A-Za-z0-9._/\-]+)`?", text, re.MULTILINE | re.IGNORECASE)
            if m:
                raw = m.group(1).strip()
                if raw.lower() not in ("n/a", "none", "tbd"):
                    clean = raw.replace("origin/", "", 1)
                    candidates.extend([f"origin/{clean}", clean])
        except Exception:
            pass
    sym = run_cmd(["git", "-C", repo_dir, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"], cwd=repo_dir)
    if sym.returncode == 0 and sym.stdout.strip():
        candidates.append(sym.stdout.strip())
    candidates.extend([
        "origin/staging", "origin/development", "origin/main",
        "origin/master", "origin/dev", "origin/production",
        "main", "master",
    ])
    for cand in candidates:
        chk = run_cmd(["git", "-C", repo_dir, "rev-parse", "--verify", "--quiet", f"{cand}^{{commit}}"], cwd=repo_dir)
        if chk.returncode == 0:
            return cand
    return ""


def run_pr_review_extra_scan(repo_dir, base_ref, output_path):
    """Run pr-code-review's zero-network static extra rules on merge-base..worktree (graceful fallback)."""
    pr_root = resolve_pr_review_root()
    if not pr_root:
        return 0, "[SKIP] pr-code-review sibling not installed (extra static parity scan skipped)."
    if not os.path.exists(os.path.join(repo_dir, ".git")):
        return 0, "[SKIP] Not a git repository (extra static parity scan skipped)."

    inline_py = r'''
import json, re, subprocess, sys
from pathlib import Path

scripts_dir, repo_str, base_ref, out_path = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
repo_dir = Path(repo_str)
sys.path.insert(0, scripts_dir)

import diff_risk_audit as dra
try:
    from env_paths import resolve_review_settings
    cfg = resolve_review_settings(repo_dir)
except Exception:
    cfg = {}
try:
    from repo_resolver import detect_repo_stack
    stacks = detect_repo_stack(repo_dir)
except Exception:
    stacks = None

diff_target = "HEAD"
if base_ref:
    mb = subprocess.run(["git", "-C", str(repo_dir), "merge-base", base_ref, "HEAD"], capture_output=True, text=True)
    if mb.returncode == 0 and mb.stdout.strip():
        diff_target = mb.stdout.strip()

res = subprocess.run(["git", "-C", str(repo_dir), "diff", "-U0", diff_target], capture_output=True, text=True, timeout=20)
if res.returncode != 0:
    res = subprocess.run(["git", "-C", str(repo_dir), "diff", "-U0"], capture_output=True, text=True, timeout=20)

added, removed = {}, {}
cur_file = rem_file = ""
cur_line = rem_line = 0
hunk_re = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")
for raw in (res.stdout or "").splitlines():
    if raw.startswith("--- a/"):
        rem_file = raw[6:].strip()
    elif raw.startswith("--- /dev/null"):
        rem_file = ""
    elif raw.startswith("+++ b/"):
        cur_file = raw[6:].strip()
    elif raw.startswith("+++ /dev/null"):
        cur_file = ""
    else:
        mh = hunk_re.match(raw)
        if mh:
            rem_line, cur_line = int(mh.group(1)), int(mh.group(2))
        elif raw.startswith("+") and not raw.startswith("+++") and cur_file:
            added.setdefault(cur_file, []).append((cur_line, raw[1:]))
            cur_line += 1
        elif raw.startswith("-") and not raw.startswith("---") and rem_file:
            removed.setdefault(rem_file, []).append((rem_line, raw[1:]))
            rem_line += 1

extra = []
if added or removed:
    try:
        extra.extend(dra.scan_extra_rules(added, settings=cfg, detected_stacks=stacks))
    except Exception:
        pass
    extra.extend(dra.scan_transitive_import_rules(repo_dir, list(added.keys()), settings=cfg))
    extra.extend(dra.scan_removed_controls(removed, added))
    extra.extend(dra.scan_test_integrity(added, removed))
    extra.extend(dra.scan_dependency_manifests(added))
    extra.extend(dra.scan_prompt_injection_lines(added))
    extra.extend(dra.scan_orm_and_async_risks(added))
    extra.extend(dra.scan_async_and_perf_risks(added))

crit = [f for f in extra if f.get("severity") == "CRITICAL"]
warns = [f for f in extra if f.get("severity") != "CRITICAL"]
receipt = {
    "engine": "pr-code-review/diff_risk_audit.py (extra-static)",
    "base_ref": base_ref or "HEAD",
    "diff_target": diff_target,
    "detected_stacks": stacks or [],
    "files_scanned": len(set(added) | set(removed)),
    "critical_count": len(crit),
    "warning_count": len(warns),
    "verdict": "FAIL" if crit else ("PASS_WITH_WARNINGS" if warns else "PASS"),
    "findings": extra[:100],
}
Path(out_path).parent.mkdir(parents=True, exist_ok=True)
Path(out_path).write_text(json.dumps(receipt, indent=2), encoding="utf-8")
print(json.dumps({"verdict": receipt["verdict"], "files": receipt["files_scanned"], "critical": crit, "warnings": warns[:5], "warning_count": len(warns)}))
'''
    try:
        proc = subprocess.run(
            [sys.executable, "-c", inline_py, os.path.join(pr_root, "scripts"), repo_dir, base_ref or "", output_path],
            capture_output=True, text=True, timeout=25,
        )
    except Exception as exc:
        return 0, f"[WARN] pr-code-review extra scan skipped ({exc})."
    if proc.returncode != 0 or not proc.stdout.strip():
        err = (proc.stderr or proc.stdout or "non-zero exit").strip().splitlines()
        return 0, f"[WARN] pr-code-review extra scan unavailable ({err[-1][:140] if err else 'unknown'})."
    try:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        return 0, "[WARN] pr-code-review extra scan returned invalid JSON."

    crit = data.get("critical") or []
    warns = data.get("warnings") or []
    warn_total = int(data.get("warning_count") or 0)
    lines = [
        f"=== PR-REVIEW PARITY STATIC SCAN: [{data.get('verdict', 'PASS')}] "
        f"(base={base_ref or 'HEAD'}, files={data.get('files', 0)}, critical={len(crit)}, warnings={warn_total}) ==="
    ]
    for f in crit:
        lines.append(f"  [CRITICAL] {f.get('rule')} {f.get('file')}:{f.get('line')} -> {f.get('message')}")
    for f in warns:
        lines.append(f"  [WARN] {f.get('rule')} {f.get('file')}:{f.get('line')} -> {f.get('message')}")
    if warn_total > len(warns):
        lines.append(f"  ... +{warn_total - len(warns)} more WARN(s) saved in {os.path.basename(output_path)}")
    return (1 if crit else 0), "\n".join(lines)


def cmd_check_local(args):
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo)
    repo_dirs = resolve_repo_dirs(task_dir, args.repo)
    if not os.path.isdir(task_dir):
        print(f"Error: Task directory not found: {task_dir}", file=sys.stderr)
        return 1
    ensure_verification_doc(task_dir)

    os.makedirs(get_probes_dir(task_dir), exist_ok=True)
    all_ok = True
    multi = len(repo_dirs) > 1

    print("=== PT CHECK-LOCAL SUMMARY ===")
    ws_root = infer_repo_dir(task_dir, args.repo)
    ws_drift = scan_workspace_repos_drift(ws_root)
    if ws_drift:
        print("--- Multi-Repo Branch & Staging Parity ---")
        for r in ws_drift:
            unm = f" | unmerged_vs_main={','.join(r['unmerged_staging'])}" if r["unmerged_staging"] else ""
            print(f"  - {r['repo']}: branch={r['branch']} | dirty={r['dirty']}{unm}")
    for idx, repo_dir in enumerate(repo_dirs):
        repo_name = os.path.basename(repo_dir)
        blast_name = f"blast_radius_receipt_{repo_name}.json" if multi else "blast_radius_receipt.json"
        blast_out = os.path.join(get_probes_dir(task_dir), blast_name)
        parity_name = f"pr_review_parity_receipt_{repo_name}.json" if multi else "pr_review_parity_receipt.json"
        parity_out = os.path.join(get_probes_dir(task_dir), parity_name)
        base_ref = resolve_base_ref(task_dir, repo_dir)

        t1_cmd = [resolve_bash(), script_path("runners", "verify_tier1.sh"), repo_dir]
        if getattr(args, "docker_service", None):
            t1_cmd += ["--docker-service", args.docker_service]
        if base_ref:
            t1_cmd += ["--base", base_ref]
        t1 = run_cmd(t1_cmd, cwd=repo_dir)
        br = run_cmd([sys.executable, script_path("security", "audit_blast_radius.py"), task_dir, repo_dir, "--output", blast_out], cwd=repo_dir)
        pr_rc, pr_out = run_pr_review_extra_scan(repo_dir, base_ref, parity_out)
        fp = run_cmd([resolve_bash(), script_path("git", "diff_fingerprint.sh"), repo_dir], cwd=repo_dir)

        if multi or repo_dir != infer_repo_dir(task_dir, args.repo):
            print(f"\n[Target Repo {idx + 1}/{len(repo_dirs)}: {repo_dir}]")
        print(t1.stdout.strip())
        if t1.stderr.strip():
            print(t1.stderr.strip(), file=sys.stderr)
        print("\n--- Blast Radius Audit ---")
        print(br.stdout.strip())
        if br.stderr.strip():
            print(br.stderr.strip(), file=sys.stderr)
        print("\n--- PR-Review Parity Scan ---")
        print(pr_out)
        print("\n--- Diff Fingerprint ---")
        print(fp.stdout.strip())

        if t1.returncode != 0 or br.returncode != 0 or pr_rc != 0:
            all_ok = False

    mirror_task_to_archive(task_dir, repo_dirs[0])
    return 0 if all_ok else 1


def resolve_task_or_repo_file(raw_path, task_dir, repo_dir):
    if not raw_path:
        return None
    if os.path.isabs(raw_path) and os.path.exists(raw_path):
        return raw_path
    swapped = None
    if "evidence/probes/" in raw_path:
        swapped = raw_path.replace("evidence/probes/", "evidence/.probes/", 1)
    elif "evidence/.probes/" in raw_path:
        swapped = raw_path.replace("evidence/.probes/", "evidence/probes/", 1)
    candidates = [
        raw_path,
        os.path.join(task_dir, raw_path),
        os.path.join(task_dir, "evidence", ".probes", raw_path),
        os.path.join(task_dir, "evidence", "probes", raw_path),
    ]
    if swapped:
        candidates.extend([swapped, os.path.join(task_dir, swapped)])
    candidates.append(os.path.join(repo_dir, raw_path))
    for candidate in candidates:
        if os.path.exists(candidate):
            return os.path.abspath(candidate)
    return os.path.abspath(os.path.join(task_dir, raw_path)) if not os.path.isabs(raw_path) else raw_path


def cmd_check_ui(args):
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo)
    repo_dir = resolve_repo_dirs(task_dir, args.repo)[0]
    if not os.path.isdir(task_dir):
        print(f"Error: Task directory not found: {task_dir}", file=sys.stderr)
        return 1
    ensure_verification_doc(task_dir)

    probes_dir = get_probes_dir(task_dir)
    shots_dir = os.path.join(task_dir, "evidence", "screenshots")
    os.makedirs(probes_dir, exist_ok=True)
    os.makedirs(shots_dir, exist_ok=True)

    resolved_urls_file = resolve_task_or_repo_file(args.urls_file, task_dir, repo_dir) if args.urls_file else None
    raw_urls = ([args.url] if args.url else []) + list(args.url_list or [])
    if resolved_urls_file and os.path.isfile(resolved_urls_file):
        with open(resolved_urls_file, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                clean = line.strip()
                if clean and not clean.startswith("#") and clean not in raw_urls:
                    raw_urls.append(clean)
    if not raw_urls:
        print("Error: Provide a target <URL>, repeatable --url, or --urls-file.", file=sys.stderr)
        return 1

    primary_url = raw_urls[0]
    parsed_url = urlparse(primary_url)
    host = (parsed_url.hostname or "").lower()
    is_local = host in ("localhost", "127.0.0.1", "0.0.0.0")
    qs = parse_qs(parsed_url.query)
    url_theme_id = (qs.get("preview_theme_id") or [None])[0]
    mode = args.mode or ("preview" if (url_theme_id or args.theme_id) else "live")
    theme_id = args.theme_id or (url_theme_id if mode == "preview" else None)

    ac_label = args.label if (args.label and args.ac == "ui") else args.ac

    # Extract git-diff probe markers in-process (zero extra subprocess, ~20ms)
    probe_targets = {"assets": [], "template_markers": [], "modified_files": []}
    if not args.skip_probe and not is_local:
        try:
            net_dir = script_path("network")
            if net_dir not in sys.path:
                sys.path.insert(0, net_dir)
            import probe_remote_receipt as pr_mod
            base_branch = pr_mod.detect_base_branch(repo_dir)
            probe_targets = pr_mod.extract_task_diff_targets(repo_dir, base_branch, task_dir=task_dir)
        except Exception:
            pass

    receipt_path = os.path.join(probes_dir, "remote_receipt.json")
    audit_out = os.path.join(probes_dir, f"ui_audit_{args.round}_{ac_label}.json")

    bundle_cmd = [
        "node",
        script_path("visual", "check_ui_bundle.js"),
        primary_url,
        "--repo", repo_dir,
        "--mode", mode,
        "--shots-dir", shots_dir,
        "--round", args.round,
        "--ac", ac_label,
        "--presets", args.presets,
        "--audit-out", audit_out,
        "--remote-receipt", receipt_path,
        "--probe-targets", json.dumps(probe_targets),
    ]
    for extra_u in raw_urls[1:]:
        bundle_cmd += ["--url", extra_u]
    if args.label:
        bundle_cmd += ["--label", args.label]
    if theme_id:
        bundle_cmd += ["--theme-id", str(theme_id)]
    if args.skip_probe or is_local:
        bundle_cmd.append("--skip-probe")
    if args.cdp:
        bundle_cmd += ["--cdp", args.cdp]
    if args.selector:
        bundle_cmd += ["--selector", args.selector]
    if args.strict_a11y:
        bundle_cmd.append("--strict-a11y")
    if args.strict_console:
        bundle_cmd.append("--strict-console")
    if args.single_load:
        bundle_cmd.append("--single-load")
    if args.viewport:
        bundle_cmd += ["--viewport", str(args.viewport)]
    if args.breakpoints:
        bundle_cmd += ["--breakpoints", args.breakpoints]
    for act in (args.action or []):
        bundle_cmd += ["--action", act]
    for act in (args.mobile_action or []):
        bundle_cmd += ["--mobile-action", act]
    for act in (args.desktop_action or []):
        bundle_cmd += ["--desktop-action", act]
    if args.flow:
        resolved_flow = resolve_task_or_repo_file(args.flow, task_dir, repo_dir)
        bundle_cmd += ["--flow", resolved_flow]
    if args.action_viewport:
        bundle_cmd += ["--action-viewport", str(args.action_viewport)]
    if args.assert_no_reload:
        bundle_cmd.append("--assert-no-reload")
    if args.assert_scroll_preserved:
        bundle_cmd.append("--assert-scroll-preserved")
    if args.compare_live:
        bundle_cmd.append("--compare-live")
    if args.no_auto_live_diff:
        bundle_cmd.append("--no-auto-live-diff")
    if args.live_url:
        bundle_cmd += ["--live-url", args.live_url]
    for exp in (args.expect_text or []):
        bundle_cmd += ["--expect-text", exp]
    for vis_sel in (args.expect_visible or []):
        bundle_cmd += ["--expect-visible", vis_sel]
    for abs_sel in (args.expect_absent or []):
        bundle_cmd += ["--expect-absent", abs_sel]
    for hid_sel in (args.expect_hidden or []):
        bundle_cmd += ["--expect-hidden", hid_sel]
    for ev in (args.expect_event or []):
        bundle_cmd += ["--expect-event", ev]
    if args.order:
        bundle_cmd += ["--order", args.order]
    if args.nowrap:
        bundle_cmd += ["--nowrap", args.nowrap]
    if args.count:
        bundle_cmd += ["--count", str(args.count)]
    if args.single_line:
        bundle_cmd += ["--single-line", args.single_line]
    if args.visible_in_viewport:
        bundle_cmd += ["--visible-in-viewport", args.visible_in_viewport]
    if args.dual_context:
        bundle_cmd.append("--dual-context")
    if getattr(args, "tmp_profile", False):
        bundle_cmd.append("--tmp-profile")
    if getattr(args, "persistent_profile", False):
        bundle_cmd.append("--persistent-profile")
    if getattr(args, "snapshot", False):
        bundle_cmd.append("--snapshot")
    if getattr(args, "annotate", False):
        bundle_cmd.append("--annotate")

    br = run_cmd(bundle_cmd, cwd=repo_dir)
    if br.stdout.strip():
        print(br.stdout.strip())
    if br.stderr.strip():
        print(br.stderr.strip(), file=sys.stderr)

    oracle_rc = 0
    if args.oracle_url:
        sel_spec = args.oracle_selectors or args.selector or "body,h1"
        oracle_out = os.path.join(probes_dir, f"oracle_diff_{args.round}_{ac_label}.json")
        ocmd = [
            "node", script_path("visual", "extract_reference_styles.js"),
            args.oracle_url, sel_spec, "--compare-url", primary_url, "--repo", repo_dir, "--output", oracle_out,
        ]
        if args.breakpoints:
            ocmd += ["--breakpoints", args.breakpoints]
        elif args.viewport:
            ocmd += ["--viewport", str(args.viewport)]
        if args.cdp:
            ocmd += ["--cdp", args.cdp]
        ores = run_cmd(ocmd, cwd=repo_dir)
        if ores.stdout.strip():
            print("\n" + ores.stdout.strip())
        if ores.stderr.strip():
            print(ores.stderr.strip(), file=sys.stderr)
        oracle_rc = ores.returncode

    mirror_task_to_archive(task_dir, repo_dir)
    return 0 if (br.returncode == 0 and oracle_rc == 0) else 1


def get_qa_only_handover_config():
    """Resolve optional QA-only handover profile markers from config/local.json or PT_QA_ONLY_MARKERS."""
    cfg = load_local_config()
    qa_cfg = cfg.get("qa_only_handover") if isinstance(cfg.get("qa_only_handover"), dict) else {}
    ticket_markers = [str(m).strip().lower() for m in (qa_cfg.get("ticket_markers") or []) if str(m).strip()]
    ws_markers = [str(m).strip().lower() for m in (qa_cfg.get("workspace_markers") or []) if str(m).strip()]
    env_markers = os.environ.get("PT_QA_ONLY_MARKERS", "").strip()
    if env_markers:
        extra = [m.strip().lower() for m in env_markers.split(",") if m.strip()]
        ticket_markers = list(dict.fromkeys(ticket_markers + extra))
        ws_markers = list(dict.fromkeys(ws_markers + extra))
    filename = str(qa_cfg.get("filename") or "qa_handover.md").strip() or "qa_handover.md"
    return {"filename": filename, "ticket_markers": ticket_markers, "workspace_markers": ws_markers}


def is_qa_only_handover_task(task_dir, repo_dir=None):
    """Detect QA-only client handover profile tasks via markers configured in config/local.json or PT_QA_ONLY_MARKERS."""
    qa_cfg = get_qa_only_handover_config()
    ticket_markers = qa_cfg["ticket_markers"]
    ws_markers = qa_cfg["workspace_markers"]
    if not ticket_markers and not ws_markers:
        return False

    if ticket_markers:
        for fn in ("00_clickup_ticket.md", "00_jira_ticket.md", "raw_data.json"):
            fp = os.path.join(task_dir, fn)
            if os.path.isfile(fp):
                try:
                    low = _read_text(fp, errors="ignore", limit=32768).lower()
                    if any(m in low for m in ticket_markers):
                        return True
                except Exception:
                    pass

    if ws_markers:
        roots = []
        inferred = infer_repo_dir(task_dir, None)
        for cand in (inferred, repo_dir):
            if cand and cand not in roots:
                roots.append(cand)
        for root in roots:
            for doc in ("AGENTS.md", "CLAUDE.md"):
                fp = os.path.join(root, doc)
                if os.path.isfile(fp):
                    try:
                        low = _read_text(fp, errors="ignore", limit=32768).lower()
                        if any(m in low for m in ws_markers):
                            return True
                    except Exception:
                        pass
    return False


# Backward-compatible alias
is_mr_project_task = is_qa_only_handover_task


def extract_handover_block(task_dir, is_mr=False):
    p03 = os.path.join(task_dir, "03_verification_and_handover.md")
    if not os.path.exists(p03):
        return None, None
    content = _read_text(p03)
    sec5_m = re.search(r"##\s*5\.\s*[^\n]*Handover[^\n]*\n(.*?)(?=\n##\s*6\.|\Z)", content, re.DOTALL | re.IGNORECASE)
    if not sec5_m:
        return None, None
    sec5 = re.sub(r"\n---\s*\Z", "", sec5_m.group(1).strip()).strip()
    opt_b = re.search(r"###\s*(?:Option\s*B|QA\s*Handover)[^\n]*\n(.+)$", sec5, re.DOTALL | re.IGNORECASE)
    if opt_b and "<QA_or_PM_Name>" not in opt_b.group(1):
        return "Option B", opt_b.group(1).strip()
    opt_a = re.search(r"###\s*Option\s*A[^\n]*\n(.+?)(?=\n###\s*(?:Option\s*B|QA\s*Handover)|\Z)", sec5, re.DOTALL | re.IGNORECASE)
    if is_mr:
        return None, None
    if opt_a:
        return "Option A", opt_a.group(1).strip()
    return "Section 5", sec5


def sync_01_status_from_03(task_dir):
    """Synchronize 01_requirement.md Status line with concrete 03 Verdict before handover health audit."""
    p01 = os.path.join(task_dir, "01_requirement.md")
    p03 = os.path.join(task_dir, "03_verification_and_handover.md")
    if not (os.path.isfile(p01) and os.path.isfile(p03)):
        return None
    txt03 = _read_text(p03, errors="ignore")
    verdict = _parse_verdict_from_03_text(txt03)
    if not verdict or re.search(r"\|\s*(?:VERDICT:)?\s*(?:READY|IN PROGRESS|PRE-CHECK|BLOCKED)|\b[XY]/[XY]\s+PASS\b|<TASK_ID>", verdict, re.IGNORECASE):
        return None
    v_up = verdict.upper()
    if "NOT STARTED" in v_up:
        return None

    target_status = None
    if (
        "READY / PASS" in v_up
        or "READY — WITH APPROVED EXCEPTIONS" in v_up
        or "READY - WITH APPROVED EXCEPTIONS" in v_up
        or (bool(re.match(r"^PASS\b", v_up)) and "PRE-CHECK" not in v_up and "PENDING" not in v_up and "NOT " not in v_up)
    ):
        target_status = "COMPLETED"
    elif "PENDING HUMAN CHECK" in v_up:
        target_status = "READY — PENDING HUMAN CHECK"
    elif "PRE-CHECK PASS" in v_up:
        target_status = "PRE-CHECK PASS (AWAITING DEPLOY)"
    elif "BLOCKED" in v_up:
        target_status = "BLOCKED"
    if not target_status:
        return None

    txt01 = _read_text(p01, errors="ignore")
    st_re = re.compile(
        r"^(\s*[-*]?\s*(?:\*{1,2})?(?:Status|Trạng thái)(?:\*{1,2})?\s*:\s*)([^\n]+)$",
        re.IGNORECASE | re.MULTILINE,
    )
    m = st_re.search(txt01)
    if not m:
        return None
    cur_raw = m.group(2).strip()
    cur_clean = cur_raw.strip("`*").strip()
    cur_up = cur_clean.upper()
    is_placeholder = cur_clean.startswith("[") and "|" in cur_clean

    already_synced = (
        not is_placeholder
        and (
            (target_status == "COMPLETED" and "COMPLETED" in cur_up)
            or (target_status == "READY — PENDING HUMAN CHECK" and "PENDING HUMAN CHECK" in cur_up)
            or (target_status == "PRE-CHECK PASS (AWAITING DEPLOY)" and "PRE-CHECK PASS" in cur_up)
            or (target_status == "BLOCKED" and "BLOCKED" in cur_up)
        )
    )
    if already_synced:
        return None

    updated_txt = txt01[:m.start(2)] + target_status + txt01[m.end(2):]
    with open(p01, "w", encoding="utf-8") as f:
        f.write(updated_txt)
    return (cur_clean, target_status)


def cmd_handover(args):
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo)
    if not os.path.isdir(task_dir):
        print(f"Error: Task directory not found: {task_dir}", file=sys.stderr)
        return 1

    dry_run = bool(getattr(args, "dry_run", False))
    repo_dir = infer_repo_dir(task_dir, args.repo)
    if not dry_run:
        migrated = migrate_legacy_probes_dir(task_dir)
        if migrated:
            print(f"[Hygiene] Migrated {migrated} legacy file(s) from evidence/probes/ to evidence/.probes/")
        pruned = prune_workspace_attempts(task_dir, repo_dir)
        if pruned:
            print(f"[Hygiene] Archived & removed {pruned} legacy checkpoint file(s) from workspace evidence/attempts/")
        synced = sync_01_status_from_03(task_dir)
        if synced:
            print(f"[Auto-Sync] Updated 01_requirement.md Status: `{synced[0]}` -> `{synced[1]}`")

    health = run_cmd([sys.executable, script_path("governance", "audit_task_health.py"), task_dir])
    print(health.stdout.strip())
    if health.stderr.strip():
        print(health.stderr.strip(), file=sys.stderr)
    if not dry_run:
        rebuild_tasks_index(os.path.dirname(task_dir))

    qa_only_cfg = get_qa_only_handover_config()
    qa_only_profile = is_qa_only_handover_task(task_dir, repo_dir)
    option_kind, text = extract_handover_block(task_dir, is_mr=qa_only_profile)
    default_filename = qa_only_cfg["filename"] if qa_only_profile else "handover.md"
    out_path = args.out or os.path.join(task_dir, "evidence", "changelog", default_filename)
    if text and not dry_run:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        print(f"\n[Exported {option_kind}] -> {out_path}")
    elif text and dry_run:
        print(f"\n[Dry-Run] Would export {option_kind} -> {out_path}")

    if qa_only_profile and not text:
        if os.path.exists(out_path):
            print(f"[Notice] QA-only client profile detected: skipping Option A handover.md; linting {default_filename} only.")
            lint = run_cmd([sys.executable, script_path("governance", "lint_handover.py"), out_path])
            print("\n" + lint.stdout.strip())
            if lint.stderr.strip():
                print(lint.stderr.strip(), file=sys.stderr)
            if not dry_run:
                mirror_task_to_archive(task_dir, repo_dir)
            return 0 if (health.returncode == 0 and lint.returncode == 0) else 1
        print(f"[Notice] QA-only client profile detected: Option A handover.md omitted; create {out_path} only.")
        if not dry_run:
            mirror_task_to_archive(task_dir, repo_dir)
        return 0 if health.returncode == 0 else 1

    lint_target = out_path if (option_kind == "Option B" and os.path.exists(out_path) and not dry_run) else task_dir
    if option_kind == "Option A":
        print("[Notice] Extracted Option A (PR Handoff). Skipping Option B QA handover lint.")
        if not dry_run:
            mirror_task_to_archive(task_dir, repo_dir)
        return 0 if health.returncode == 0 else 1

    lint = run_cmd([sys.executable, script_path("governance", "lint_handover.py"), lint_target])
    print("\n" + lint.stdout.strip())
    if lint.stderr.strip():
        print(lint.stderr.strip(), file=sys.stderr)

    if not dry_run:
        mirror_task_to_archive(task_dir, repo_dir)
    return 0 if (health.returncode == 0 and lint.returncode == 0) else 1


def cmd_preflight(args):
    """Run git_preflight.sh across resolved repository(ies), auto-reading Expected & Base Branch from 02."""
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo)
    repo_dirs = resolve_repo_dirs(task_dir, args.repo)
    task_id = os.path.basename(os.path.abspath(task_dir)) if os.path.isdir(task_dir) else os.path.basename(args.task.rstrip("/\\"))

    expected_branch = getattr(args, "branch", None)
    base_branch = getattr(args, "base", None)
    p02 = os.path.join(task_dir, "02_analysis_and_estimation.md")
    if os.path.isfile(p02):
        txt02 = _read_text(p02, errors="ignore")
        if not expected_branch:
            m_eb = re.search(r"^\s*-\s*\*\*(?:Expected|Feature|Target)\s+Branch\*\*\s*:\s*`?([^`\n(]+)`?", txt02, re.IGNORECASE | re.MULTILINE)
            if m_eb:
                cand = m_eb.group(1).strip()
                if cand and not cand.startswith("<") and cand.lower() not in ("n/a", "none", "tbd"):
                    expected_branch = cand
    if not expected_branch:
        expected_branch = task_id

    rc = 0
    for idx, rdir in enumerate(repo_dirs):
        resolved_base = base_branch
        if not resolved_base:
            ref = resolve_base_ref(task_dir, rdir) if os.path.isdir(task_dir) else ""
            resolved_base = ref.replace("origin/", "", 1) if ref else "main"
        cmd = [resolve_bash(), script_path("git", "git_preflight.sh"), "--repo", rdir, expected_branch, resolved_base]
        res = run_cmd(cmd, cwd=rdir)
        if len(repo_dirs) > 1:
            print(f"[Repo {idx + 1}/{len(repo_dirs)}: {rdir}]")
        if res.stdout.strip():
            print(res.stdout.strip())
        if res.stderr.strip():
            print(res.stderr.strip(), file=sys.stderr)
        if res.returncode != 0 and rc == 0:
            rc = res.returncode
    return rc


def cmd_feedback(args):
    """Triage, classify, and resolve feedback_ledger.json items via triage_feedback.py."""
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo)
    if not os.path.isdir(task_dir) and not (os.path.isfile(args.task) and args.task.endswith(".json")):
        print(f"Error: Task directory not found: {task_dir}", file=sys.stderr)
        return 1
    target = args.task if (os.path.isfile(args.task) and args.task.endswith(".json")) else task_dir
    cmd = [sys.executable, script_path("governance", "triage_feedback.py"), target]
    if getattr(args, "out", None):
        cmd.append(args.out)
    if getattr(args, "resolve", None):
        cmd += ["--resolve", args.resolve]
    if getattr(args, "bucket", None):
        cmd += ["--bucket", args.bucket]
    if getattr(args, "round_num", None):
        cmd += ["--round", str(args.round_num)]
    if getattr(args, "criteria", None):
        cmd += ["--criteria", args.criteria]
    if getattr(args, "evidence", None):
        cmd += ["--evidence", args.evidence]
    if getattr(args, "json", False):
        cmd.append("--json")
    res = run_cmd(cmd)
    if res.stdout.strip():
        print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)
    if getattr(args, "resolve", None) and os.path.isdir(task_dir):
        mirror_task_to_archive(task_dir, infer_repo_dir(task_dir, args.repo))
    return res.returncode


def cmd_restore(args):
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo, allow_create=True)
    repo_dir = infer_repo_dir(task_dir, args.repo)
    archive_dir = get_archive_dir(repo_dir, task_dir)

    if not os.path.isdir(archive_dir):
        # Fallback: search archive across all repos if --repo was omitted
        candidates = sorted(glob.glob(os.path.join(ARCHIVE_ROOT, "*", os.path.basename(task_dir))))
        if len(candidates) == 1 and os.path.isdir(candidates[0]):
            archive_dir = candidates[0]
        else:
            print(f"Error: No archive found at {archive_dir}", file=sys.stderr)
            if candidates:
                print("Matching archives in other repos:", file=sys.stderr)
                for c in candidates:
                    print(f"  - {c}", file=sys.stderr)
            return 1

    restored = 0
    skipped = 0
    for root, dirs, files in os.walk(archive_dir):
        rel_root = os.path.relpath(root, archive_dir)
        if rel_root == ".":
            dirs[:] = [d for d in dirs if d != "attempts"]
        elif rel_root == "evidence":
            dirs[:] = [d for d in dirs if d != "attempts"]
        dst_dir = task_dir if rel_root == "." else os.path.join(task_dir, rel_root)
        os.makedirs(dst_dir, exist_ok=True)
        for fname in files:
            src_f = os.path.join(root, fname)
            dst_f = os.path.join(dst_dir, fname)
            if os.path.exists(dst_f) and not args.force:
                skipped += 1
                continue
            shutil.copy2(src_f, dst_f)
            restored += 1

    print(f"=== PT RESTORE COMPLETE ===")
    print(f"Archive  : {archive_dir}")
    print(f"Target   : {task_dir}")
    print(f"Restored : {restored} file(s) | Skipped (already present): {skipped} file(s)")
    if skipped and not args.force:
        print("Tip: Pass --force to overwrite existing files in target task directory.")
    return 0


def cmd_check_perf(args):
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo)
    repo_dir = resolve_repo_dirs(task_dir, args.repo)[0]
    if not os.path.isdir(task_dir):
        print(f"Error: Task directory not found: {task_dir}", file=sys.stderr)
        return 1
    ensure_verification_doc(task_dir)
    probes_dir = get_probes_dir(task_dir)
    os.makedirs(probes_dir, exist_ok=True)
    out_path = os.path.join(probes_dir, f"perf_receipt_{args.label}.json")
    cmd = [sys.executable, script_path("perf", "audit_performance.py"), "--repo", repo_dir, "--output", out_path]
    if args.url or args.url_flag:
        cmd += ["--url", args.url_flag or args.url]
    if args.baseline_url:
        cmd += ["--baseline-url", args.baseline_url]
    if args.compare_live:
        cmd.append("--compare-live")
    if args.cdp:
        cmd += ["--cdp", args.cdp]
    if args.viewport:
        cmd += ["--viewport", str(args.viewport)]
    if args.cache_mode:
        cmd += ["--cache-mode", args.cache_mode]
    if args.mobile_throttle:
        cmd.append("--mobile-throttle")
    if args.block_third_party:
        cmd.append("--block-third-party")
    if args.runs:
        cmd += ["--runs", str(args.runs)]
    if args.warmup is not None:
        cmd += ["--warmup", str(args.warmup)]
    if args.leak_cycles:
        cmd += ["--leak-cycles", str(args.leak_cycles)]
    for act in (args.action or []):
        cmd += ["--action", act]
    if args.cmd:
        cmd += ["--cmd", args.cmd]
    if args.baseline_cmd:
        cmd += ["--baseline-cmd", args.baseline_cmd]
    if args.max_p95_regression_pct is not None:
        cmd += ["--max-p95-regression-pct", str(args.max_p95_regression_pct)]
    if args.docker_service:
        cmd += ["--docker-service", args.docker_service]
    if args.docker_stats:
        cmd.append("--docker-stats")
    if args.docker_container:
        cmd += ["--docker-container", args.docker_container]
    if args.burst_url:
        cmd += ["--burst-url", args.burst_url]
    if args.burst_requests:
        cmd += ["--burst-requests", str(args.burst_requests)]
    if args.concurrency:
        cmd += ["--concurrency", str(args.concurrency)]
    if args.bundle:
        cmd.append("--bundle")
    for art in (args.artifact or []):
        cmd += ["--artifact", art]
    if args.docker_image:
        cmd += ["--docker-image", args.docker_image]
    if args.max_delta_kb is not None:
        cmd += ["--max-delta-kb", str(args.max_delta_kb)]
    res = run_cmd(cmd, cwd=repo_dir)
    if res.stdout.strip():
        print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)
    mirror_task_to_archive(task_dir, repo_dir)
    return res.returncode


def cmd_check_api(args):
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo)
    repo_dir = resolve_repo_dirs(task_dir, args.repo)[0]
    if not os.path.isdir(task_dir):
        print(f"Error: Task directory not found: {task_dir}", file=sys.stderr)
        return 1
    ensure_verification_doc(task_dir)
    probes_dir = get_probes_dir(task_dir)
    os.makedirs(probes_dir, exist_ok=True)

    # Optional GTM Live vs Staging Parity Diff mode
    if args.gtm_live and args.gtm_staging:
        gtm_out = os.path.join(probes_dir, f"gtm_diff_{args.label}.json")
        gcmd = [
            sys.executable, script_path("network", "diff_gtm_containers.py"),
            "--live", resolve_task_or_repo_file(args.gtm_live, task_dir, repo_dir) if os.path.exists(args.gtm_live) else args.gtm_live,
            "--staging", resolve_task_or_repo_file(args.gtm_staging, task_dir, repo_dir) if os.path.exists(args.gtm_staging) else args.gtm_staging,
            "--output", gtm_out,
        ]
        if args.gtm_search:
            gcmd += ["--search", args.gtm_search]
        gres = run_cmd(gcmd, cwd=repo_dir)
        if gres.stdout.strip():
            print(gres.stdout.strip())
        if gres.stderr.strip():
            print(gres.stderr.strip(), file=sys.stderr)
        if not (args.url or args.url_flag or args.scenario or args.auth_matrix):
            mirror_task_to_archive(task_dir, repo_dir)
            return gres.returncode

    out_path = os.path.join(probes_dir, f"api_receipt_{args.label}.json")
    cmd = [sys.executable, script_path("network", "audit_api_contract.py"), "--output", out_path]
    if args.url or args.url_flag:
        cmd += ["--url", args.url_flag or args.url]
    if args.method:
        cmd += ["--method", args.method]
    for h in (args.header or []):
        cmd += ["--header", h]
    if args.data:
        cmd += ["--data", args.data]
    if args.graphql_query:
        cmd += ["--graphql-query", args.graphql_query]
    if args.graphql_file:
        cmd += ["--graphql-file", resolve_task_or_repo_file(args.graphql_file, task_dir, repo_dir)]
    if args.graphql_vars:
        cmd += ["--graphql-vars", args.graphql_vars]
    if args.expect_status is not None:
        cmd += ["--expect-status", str(args.expect_status)]
    for ef in (args.expect_field or []):
        cmd += ["--expect-field", ef]
    if args.check_cache:
        cmd.append("--check-cache")
    if args.schema:
        cmd += ["--schema", resolve_task_or_repo_file(args.schema, task_dir, repo_dir)]
    if args.baseline_url:
        cmd += ["--baseline-url", args.baseline_url]
    if args.baseline_json:
        cmd += ["--baseline-json", resolve_task_or_repo_file(args.baseline_json, task_dir, repo_dir)]
    if args.probe_auth_guard:
        cmd.append("--probe-auth-guard")
    if args.auth_matrix:
        cmd += ["--auth-matrix", resolve_task_or_repo_file(args.auth_matrix, task_dir, repo_dir)]
    if args.race_once:
        cmd += ["--race-once", str(args.race_once)]
        if args.race_expect_win:
            cmd += ["--race-expect-win", args.race_expect_win]
        if args.race_expect_conflict:
            cmd += ["--race-expect-conflict", args.race_expect_conflict]
        if args.race_expect_win_count is not None:
            cmd += ["--race-expect-win-count", str(args.race_expect_win_count)]
    if args.runs:
        cmd += ["--runs", str(args.runs)]
    if args.warmup is not None:
        cmd += ["--warmup", str(args.warmup)]
    if args.concurrency:
        cmd += ["--concurrency", str(args.concurrency)]
    if args.max_latency is not None:
        cmd += ["--max-latency", str(args.max_latency)]
    if args.scenario:
        cmd += ["--scenario", resolve_task_or_repo_file(args.scenario, task_dir, repo_dir)]
    res = run_cmd(cmd, cwd=repo_dir)
    if res.stdout.strip():
        print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)
    mirror_task_to_archive(task_dir, repo_dir)
    return res.returncode


def cmd_check_db(args):
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo)
    repo_dir = resolve_repo_dirs(task_dir, args.repo)[0]
    if not os.path.isdir(task_dir):
        print(f"Error: Task directory not found: {task_dir}", file=sys.stderr)
        return 1
    ensure_verification_doc(task_dir)
    probes_dir = get_probes_dir(task_dir)
    os.makedirs(probes_dir, exist_ok=True)
    out_path = os.path.join(probes_dir, f"db_receipt_{args.label}.json")
    cmd = [sys.executable, script_path("data", "audit_db_safety.py"), "--repo", repo_dir, "--output", out_path]
    for mf in (args.migration_file or []):
        cmd += ["--migration-file", mf]
    if args.explain:
        cmd += ["--explain", args.explain]
    if args.docker_container:
        cmd += ["--docker-container", args.docker_container]
    if args.docker_service:
        cmd += ["--docker-service", args.docker_service]
    if args.dsn_env:
        cmd += ["--dsn-env", args.dsn_env]
    if args.sqlite:
        cmd += ["--sqlite", args.sqlite]
    if args.max_query_ms is not None:
        cmd += ["--max-query-ms", str(args.max_query_ms)]
    if args.db_health:
        cmd.append("--db-health")
    res = run_cmd(cmd, cwd=repo_dir)
    if res.stdout.strip():
        print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)
    mirror_task_to_archive(task_dir, repo_dir)
    return res.returncode


def _parse_et_hours_from_02(txt02):
    """Parse Dev ET hours across canonical, backticked, qualified, and breakdown formats."""
    if not txt02:
        return None
    patterns = [
        # e.g. **Dev ET**: `1.5h` | **Dev ET (Remaining)**: 3.25h | **Dev ET**: **Option A: 2.0h**
        r"(?:Independent Engineering Estimate \(ET\)|Dev ET(?:\s*\([^)\n]{1,25}\))?)\*{0,2}\s*:\s*(?:\*{0,2}(?:Option\s+[A-Z]\s*:\s*|Dev\s*:\s*))?`?\*{0,2}([0-9]+(?:\.[0-9]+)?)\s*h",
        # e.g. **Total Estimated Time (ET)**: **11.0h** (Dev: 8.0h | QA: 3.0h)
        r"Total Estimated Time \(ET\)[^\n]*?\(\s*Dev\s*:\s*`?\*{0,2}([0-9]+(?:\.[0-9]+)?)\s*h",
        # e.g. **Total Estimated Time (ET)**: 5.0h | **Investigation Effort Delivered**: 3.0h Dev
        r"(?:Total Estimated Time \(ET\)|Investigation Effort(?: Delivered)?)\*{0,2}\s*:\s*`?\*{0,2}([0-9]+(?:\.[0-9]+)?)\s*h",
        # e.g. Estimate for Standalone Fix: **2.0h Dev | 0.5h QA**
        r"Estimate[^\n:]{0,30}:\s*\*{0,2}`?([0-9]+(?:\.[0-9]+)?)\s*h\s*Dev\b",
    ]
    for pat in patterns:
        m = re.search(pat, txt02, re.IGNORECASE)
        if m:
            try:
                val = float(m.group(1))
                if val > 0:
                    return val
            except ValueError:
                pass

    # Fallback: sum the 3 canonical breakdown headings if present
    parts = []
    for h_pat in (
        r"Technical Investigation[^\n:]{0,45}:\s*`?\*{0,2}([0-9]+(?:\.[0-9]+)?)\s*h",
        r"Implementation(?:\s*\([^)\n]{1,65}\))?\*{0,2}\s*:\s*`?\*{0,2}([0-9]+(?:\.[0-9]+)?)\s*h",
        r"Dev Self-Test[^\n:]{0,30}:\s*`?\*{0,2}([0-9]+(?:\.[0-9]+)?)\s*h",
    ):
        mh = re.search(h_pat, txt02, re.IGNORECASE)
        if mh:
            try:
                parts.append(float(mh.group(1)))
            except ValueError:
                pass
    if len(parts) >= 2 and sum(parts) > 0:
        return round(sum(parts), 2)
    return None


def cmd_stats(args):
    """Zero-token ROI telemetry: measures docs size, transcript KB/hr ET, subagents, and QA feedback across recent tasks."""
    import time as _time
    cutoff = _time.time() - (max(1, args.days) * 86400)
    brain_dir = os.path.expanduser(
        args.brain_dir or os.environ.get("PT_BRAIN_DIR") or _LOCAL_CFG.get("brain_dir") or "~/.gemini/antigravity/brain"
    )

    # Index recent brain transcripts by primary owned Task ID (supports same-project batch sprint sessions)
    tx_by_task = {}
    if os.path.isdir(brain_dir):
        for tf in glob.glob(os.path.join(brain_dir, "*", ".system_generated", "logs", "transcript.jsonl")):
            try:
                st = os.stat(tf)
                if st.st_mtime < cutoff:
                    continue
                raw = _read_text(tf, errors="ignore")
                path_hits = re.findall(r"tasks/([A-Za-z0-9][A-Za-z0-9_\-]{2,32})/", raw)
                counts = {}
                for tid in path_hits:
                    if tid in ("CONSTRAINTS.md", "_index.md", "subtasks", "evidence"):
                        continue
                    counts[tid] = counts.get(tid, 0) + 1
                if not counts:
                    continue
                total_hits = sum(counts.values())
                top_cnt = max(counts.values())

                # Distinguish cross-project meta/audit chats from same-project multi-ticket sprint sessions (e.g. BCN-154..158)
                prefix_hits = {}
                for tid, c in counts.items():
                    pfx = tid.split("-")[0].upper() if "-" in tid else tid[:5].upper()
                    prefix_hits[pfx] = prefix_hits.get(pfx, 0) + c
                top_prefix_share = (max(prefix_hits.values()) / max(1, total_hits)) if prefix_hits else 0.0
                is_same_project_batch = top_prefix_share >= 0.75 and total_hits >= 15

                if len(counts) >= 6 and (top_cnt / max(1, total_hits)) < 0.35 and not is_same_project_batch:
                    continue

                kb = round(st.st_size / 1024.0, 1)
                subs = len(re.findall(r'"invoke_subagent"', raw))
                min_owner_hits = max(5, top_cnt * 0.25) if is_same_project_batch else max(3, top_cnt * 0.4)
                owners = [tid for tid, c in counts.items() if c >= min_owner_hits]
                if not owners:
                    continue
                owner_hits_sum = max(1, sum(counts[tid] for tid in owners))
                for tid in owners:
                    weight = counts[tid] / owner_hits_sum
                    cur = tx_by_task.setdefault(tid, {"kb": 0.0, "sessions": 0, "subagents": 0})
                    cur["kb"] = round(cur["kb"] + (kb * weight), 1)
                    cur["sessions"] += 1
                    cur["subagents"] += subs if len(owners) == 1 else round(subs * weight)
            except Exception:
                pass

    # Discover task folders
    search_bases = []
    if args.repo:
        search_bases.append(os.path.abspath(args.repo))
    else:
        for ws in get_workspaces_roots():
            for proj in sorted(glob.glob(os.path.join(ws, "*"))):
                if os.path.isdir(os.path.join(proj, "tasks")):
                    search_bases.append(proj)
        if os.path.isdir(os.path.join(os.getcwd(), "tasks")) and os.getcwd() not in search_bases:
            search_bases.append(os.getcwd())

    rows = []
    for proj_dir in search_bases:
        troot = os.path.join(proj_dir, "tasks")
        if not os.path.isdir(troot):
            continue
        for entry in sorted(os.listdir(troot)):
            tdir = os.path.join(troot, entry)
            if not os.path.isdir(tdir):
                continue
            doc_paths = [os.path.join(tdir, f) for f in ("01_requirement.md", "02_analysis_and_estimation.md", "03_verification_and_handover.md") if os.path.isfile(os.path.join(tdir, f))]
            if not doc_paths:
                continue
            latest_m = max(os.path.getmtime(p) for p in doc_paths)
            if latest_m < cutoff:
                continue
            docs_kb = round(sum(os.path.getsize(p) for p in doc_paths) / 1024.0, 1)

            profile = "?"
            et_hr = None
            has_real_delta = False
            p02 = os.path.join(tdir, "02_analysis_and_estimation.md")
            if os.path.isfile(p02):
                txt02 = _read_text(p02, errors="ignore")
                mp = re.search(r"Execution Profile\*{0,2}[ \t]*:[ \t]*`?\*{0,2}([A-Za-z][A-Za-z0-9/\-]*)", txt02)
                if mp:
                    profile = mp.group(1).strip().upper()
                elif os.path.isdir(os.path.join(tdir, "subtasks")):
                    profile = "EPIC"
                elif os.path.isfile(os.path.join(tdir, "evidence", "changelog", "et.md")):
                    profile = "ET-ONLY"
                et_hr = _parse_et_hours_from_02(txt02)
                m_delta = re.search(r"^##+\s*7\.\s*Delta Plan(.*)$", txt02, re.MULTILINE)
                if m_delta and "Optional - QA Re-opens" not in m_delta.group(1) and "<Bucket>" not in txt02[m_delta.start():]:
                    has_real_delta = True

            ledger_defects = 0
            fl = os.path.join(tdir, "evidence", "sync", "feedback_ledger.json")
            if os.path.isfile(fl):
                try:
                    fd = json.loads(_read_text(fl, errors="ignore"))
                    items = fd.get("items", fd) if isinstance(fd, dict) else fd
                    if isinstance(items, list):
                        for it in items:
                            if not isinstance(it, dict):
                                continue
                            b_val = str(it.get("triage_bucket") or it.get("classification") or it.get("bucket") or "").lower()
                            if any(k in b_val for k in ("defect", "bug", "code fix")):
                                ledger_defects += 1
                except Exception:
                    pass
            reopen_defects = max(ledger_defects, 1 if has_real_delta else 0)

            tx = tx_by_task.get(entry) or {"kb": 0.0, "sessions": 0, "subagents": 0}
            kb_per_hr = round(tx["kb"] / et_hr, 1) if (et_hr and et_hr > 0 and tx["kb"] > 0) else None
            rows.append({
                "project": os.path.basename(proj_dir),
                "task": entry,
                "profile": profile,
                "et_hr": et_hr,
                "docs_kb": docs_kb,
                "transcript_kb": tx["kb"],
                "kb_per_et_hr": kb_per_hr,
                "subagents": tx["subagents"],
                "reopen_defects": reopen_defects,
                "mtime": latest_m,
            })

    rows.sort(key=lambda r: r["mtime"], reverse=True)
    n = len(rows)
    avg_docs = round(sum(r["docs_kb"] for r in rows) / n, 1) if n else 0.0
    tx_rows = [r for r in rows if r["transcript_kb"] > 0]
    avg_tx = round(sum(r["transcript_kb"] for r in tx_rows) / len(tx_rows), 1) if tx_rows else 0.0
    ftr_pct = round(sum(1 for r in rows if r["reopen_defects"] == 0) * 100.0 / n, 1) if n else 0.0

    if args.json:
        print(json.dumps({"days": args.days, "count": n, "avg_docs_kb": avg_docs, "avg_transcript_kb": avg_tx, "first_time_right_pct": ftr_pct, "tasks": rows}, indent=2))
        return 0

    print(f"=== PROCESS-TASK ROI STATS (last {args.days}d | {n} task(s)) ===")
    print(f"Summary: avg_docs={avg_docs}KB | avg_transcript={avg_tx}KB | first_time_right={ftr_pct}%\n")
    print(f"{'Task':<26} {'Profile':<9} {'ET(h)':>5} {'DocsKB':>7} {'TxKB':>8} {'KB/hr':>7} {'Sub':>3} {'Reopen':>6}")
    print("-" * 78)
    for r in rows[:30]:
        label = f"{r['project'][:11]}/{r['task']}"[:26]
        et_s = f"{r['et_hr']:.1f}" if r["et_hr"] is not None else "-"
        kph_s = f"{r['kb_per_et_hr']:.0f}" if r["kb_per_et_hr"] is not None else "-"
        print(f"{label:<26} {r['profile']:<9} {et_s:>5} {r['docs_kb']:>7.1f} {r['transcript_kb']:>8.1f} {kph_s:>7} {r['subagents']:>3} {r['reopen_defects']:>6}")
    return 0


def cmd_doctor(args):
    """Self-check environment readiness, optional tools, local config validity, and skill version parity."""
    import importlib.util

    checks = []

    def add_check(name, ok, required, detail):
        checks.append({"name": name, "ok": bool(ok), "required": bool(required), "detail": detail})

    # 1. Required runtimes & CLI tools
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    add_check("python", sys.version_info >= (3, 10), True, f"Python {py_ver} (requires >=3.10)")

    node_bin = shutil.which("node")
    node_ok, node_detail = False, "not found in PATH"
    if node_bin:
        nr = run_cmd([node_bin, "-v"])
        ver_str = nr.stdout.strip()
        m_v = re.match(r"v?(\d+)", ver_str)
        node_ok = bool(m_v and int(m_v.group(1)) >= 18)
        node_detail = f"{ver_str} ({node_bin}, requires >=18)"
    add_check("node", node_ok, True, node_detail)

    for tool_name in ("git", "curl"):
        tb = shutil.which(tool_name)
        add_check(tool_name, bool(tb), True, tb or "not found in PATH")

    bash_bin = resolve_bash()
    bash_ok = os.path.isfile(bash_bin) or bool(shutil.which(bash_bin))
    add_check("bash", bash_ok, True, bash_bin if bash_ok else "not found")

    # 2. Browser & Optional tools
    chrome_cands = [os.environ.get("CHROME_BIN", "")] + [
        shutil.which(c) or "" for c in ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser")
    ]
    chrome_bin = next((c for c in chrome_cands if c and os.path.exists(c)), "")
    add_check("chrome", bool(chrome_bin), False, chrome_bin or "not found (needed for check-ui / CDP)")

    for opt_tool, desc in (("rg", "ripgrep (fast search)"), ("docker", "Docker CLI"), ("markitdown", "document conversion")):
        ob = shutil.which(opt_tool)
        add_check(opt_tool, bool(ob), False, ob or f"not installed ({desc})")

    has_pil = importlib.util.find_spec("PIL") is not None
    add_check("pillow", has_pil, False, "installed" if has_pil else "not installed (optional for diff_visual_snapshots.py)")

    # 2b. Primary browser skill (repo-browser-session) + chrome.sh template drift check
    rbs_candidates = [
        os.environ.get("REPO_BROWSER_SKILL_DIR", "").strip(),
        os.path.join(os.path.dirname(SKILL_ROOT), "repo-browser-session"),
        os.path.expanduser("~/.gemini/config/skills/repo-browser-session"),
        os.path.expanduser("~/.gemini/antigravity/skills/repo-browser-session"),
        os.path.expanduser("~/.claude/skills/repo-browser-session"),
        os.path.expanduser("~/.codex/skills/repo-browser-session"),
        os.path.expanduser("~/.agents/skills/repo-browser-session"),
    ]
    rbs_dir = next((c for c in rbs_candidates if c and os.path.isfile(os.path.join(c, "scripts", "core.mjs"))), None)
    if not rbs_dir:
        add_check("repo_browser_session", False, False, "not installed (recommended primary browser session manager)")
    else:
        repo_chrome_sh = os.path.join(os.getcwd(), ".browser", "bin", "chrome.sh")
        tmpl_chrome_sh = os.path.join(rbs_dir, "templates", "chrome.sh")
        if os.path.isfile(repo_chrome_sh) and os.path.isfile(tmpl_chrome_sh):
            import hashlib
            with open(repo_chrome_sh, "rb") as fh_repo:
                h_repo = hashlib.sha256(fh_repo.read()).hexdigest()
            with open(tmpl_chrome_sh, "rb") as fh_tmpl:
                h_tmpl = hashlib.sha256(fh_tmpl.read()).hexdigest()
            if h_repo == h_tmpl:
                add_check("repo_browser_session", True, False, f"core.mjs ok ({rbs_dir}); .browser/bin/chrome.sh up-to-date")
            else:
                add_check(
                    "repo_browser_session",
                    False,
                    False,
                    f"core.mjs ok ({rbs_dir}); .browser/bin/chrome.sh OUTDATED (run sync-all-chrome-sh.sh)",
                )
        else:
            add_check("repo_browser_session", True, False, f"core.mjs ok ({rbs_dir})")

    # 3. Local config check
    cfg_candidates = []
    if os.environ.get("PT_LOCAL_CONFIG", "").strip():
        cfg_candidates.append(os.path.expanduser(os.environ["PT_LOCAL_CONFIG"].strip()))
    cfg_candidates.extend([
        os.path.join(SKILL_ROOT, "config", "local.json"),
        os.path.expanduser("~/.config/process-task/local.json"),
    ])
    found_cfg = next((c for c in cfg_candidates if os.path.isfile(c)), None)
    if found_cfg:
        try:
            parsed = json.loads(_read_text(found_cfg))
            cfg_ok = isinstance(parsed, dict)
            add_check("local_config", cfg_ok, True, f"valid JSON ({found_cfg})" if cfg_ok else f"expected JSON object ({found_cfg})")
        except Exception as exc:
            add_check("local_config", False, True, f"invalid JSON in {found_cfg}: {exc}")
    else:
        add_check("local_config", True, False, "not configured (using zero-config defaults; copy config/local.example.json to customize)")

    # 4. Version parity across skill.json, config/task_lifecycle.yaml, README.md
    versions = {}
    sj_path = os.path.join(SKILL_ROOT, "skill.json")
    if os.path.isfile(sj_path):
        try:
            versions["skill.json"] = str(json.loads(_read_text(sj_path)).get("version", ""))
        except Exception:
            versions["skill.json"] = "parse_error"
    lc_path = os.path.join(SKILL_ROOT, "config", "task_lifecycle.yaml")
    if os.path.isfile(lc_path):
        m_lc = re.search(r'^version:\s*["\']?([0-9]+\.[0-9]+(?:\.[0-9]+)?)["\']?', _read_text(lc_path), re.MULTILINE)
        versions["task_lifecycle.yaml"] = m_lc.group(1) if m_lc else "missing"
    rm_path = os.path.join(SKILL_ROOT, "README.md")
    if os.path.isfile(rm_path):
        m_rm = re.search(r"\bv([0-9]+\.[0-9]+\.[0-9]+)\b", _read_text(rm_path, limit=500))
        versions["README.md"] = m_rm.group(1) if m_rm else "missing"
    unique_vers = set(versions.values())
    ver_ok = len(unique_vers) == 1 and "" not in unique_vers and "missing" not in unique_vers and "parse_error" not in unique_vers
    ver_detail = ", ".join(f"{k}={v}" for k, v in versions.items())
    add_check("version_parity", ver_ok, True, ver_detail)

    req_failures = [c for c in checks if c["required"] and not c["ok"]]
    opt_warnings = [c for c in checks if not c["required"] and not c["ok"]]
    verdict = "FAIL" if req_failures else ("PASS_WITH_WARNINGS" if opt_warnings else "PASS")

    if args.json:
        print(json.dumps({"verdict": verdict, "skill_root": SKILL_ROOT, "versions": versions, "checks": checks}, indent=2))
        return 1 if req_failures else 0

    print(f"=== PROCESS-TASK DOCTOR: [{verdict}] ===")
    print(f"Skill Root: {SKILL_ROOT}\n")
    for c in checks:
        tag = "OK" if c["ok"] else ("FAIL" if c["required"] else "WARN")
        kind = "required" if c["required"] else "optional"
        print(f"  [{tag:<4}] {c['name']:<15} ({kind:<8}): {c['detail']}")
    return 1 if req_failures else 0


def main():
    parser = argparse.ArgumentParser(description="Unified CLI Orchestrator for process-task")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Resolve task, scaffold workspace, detect toolchain & pending feedback")
    p_init.add_argument("task", help="Task ID or directory path")
    p_init.add_argument("--repo", help="Target repository directory")
    p_init.add_argument("--epic", action="store_true", help="Scaffold EPIC templates")
    p_init.add_argument("--et-only", action="store_true", help="Scaffold 01+02 only (skip 03)")
    p_init.add_argument("--json", action="store_true", help="Output JSON summary")

    p_pf = sub.add_parser("preflight", help="Validate git branch & working tree cleanliness across resolved target repo(s)")
    p_pf.add_argument("task", help="Task ID or directory path")
    p_pf.add_argument("--repo", help="Target repository directory")
    p_pf.add_argument("--branch", help="Explicit expected feature branch (default: read from 02 or <TASK_ID>)")
    p_pf.add_argument("--base", help="Explicit base branch (default: read from 02 or auto-detected)")

    p_fb = sub.add_parser("feedback", help="Triage, classify, and resolve feedback_ledger.json items")
    p_fb.add_argument("task", help="Task ID, directory path, or feedback_ledger.json path")
    p_fb.add_argument("--repo", help="Target repository directory")
    p_fb.add_argument("--resolve", help="Comma-separated item IDs to mark addressed, or 'all' for all pending items")
    p_fb.add_argument("--bucket", help="Canonical bucket: 'Defect in Scope' | 'Scope Change' | 'Precondition Mismatch' | 'Question' | 'Duplicate'")
    p_fb.add_argument("--round", dest="round_num", help="Feedback round number/label (e.g. 2)")
    p_fb.add_argument("--criteria", help="Comma-separated linked criteria IDs (e.g. AC 1,QA 2)")
    p_fb.add_argument("--evidence", help="Comma-separated linked evidence paths")
    p_fb.add_argument("--out", help="Optional file path to save generated Delta Plan markdown")
    p_fb.add_argument("--json", action="store_true", help="Output JSON summary")

    p_local = sub.add_parser("check-local", help="Run Tier 1 + senior diff audit + Docker health + blast radius + diff fingerprint")
    p_local.add_argument("task", help="Task ID or directory path")
    p_local.add_argument("--repo", help="Target repository directory")
    p_local.add_argument("--docker-service", help="Execute language runtime checks inside this docker compose service")

    p_ui = sub.add_parser("check-ui", help="Run remote probe + session sanitize + viewports + UI audit + geometry")
    p_ui.add_argument("task", help="Task ID or directory path")
    p_ui.add_argument("url", nargs="?", help="Primary target URL to verify (optional when using --url or --urls-file)")
    p_ui.add_argument("--url", dest="url_list", action="append", help="Additional or repeatable target URL for multi-URL batch sweep")
    p_ui.add_argument("--urls-file", help="Path to newline-separated URLs file for multi-page Batch-Verify sweep")
    p_ui.add_argument("--repo", help="Target repository directory")
    p_ui.add_argument("--round", default="r1", help="Verification round prefix (default: r1)")
    p_ui.add_argument("--ac", default="ui", help="AC label prefix (default: ui)")
    p_ui.add_argument("--label", help="Alias for --ac (e.g. --label r0_baseline)")
    p_ui.add_argument("--mode", default=None, choices=["live", "preview"], help="Session mode (auto-detects preview if ?preview_theme_id= in URL)")
    p_ui.add_argument("--theme-id", help="Expected Shopify preview theme ID")
    p_ui.add_argument("--selector", help="Component CSS selector for scoped audit_ui_page")
    p_ui.add_argument("--presets", default="standard", help="Viewport preset group")
    p_ui.add_argument("--skip-probe", action="store_true", help="Skip remote deployment receipt probe")
    p_ui.add_argument("--cdp", help="Explicit CDP URL or port")
    p_ui.add_argument("--single-load", action="store_true", help="Fast 1-load mode for pure CSS tweaks (default is Dual-Fresh: Mobile 375px + Desktop 1440px)")
    p_ui.add_argument("--viewport", type=int, help="Single explicit viewport width (implies --single-load)")
    p_ui.add_argument("--breakpoints", help="Comma-separated boundary viewport widths to sweep (e.g. 640,641,900,901,1100,1101)")
    p_ui.add_argument("--oracle-url", help="Design Oracle URL (Storybook/prototype/live) for computed CSS token parity diff")
    p_ui.add_argument("--oracle-selectors", help="Comma-separated selectors for --oracle-url diff (default: --selector or body,h1)")
    p_ui.add_argument("--action", action="append", help="Inline UI action on both contexts: click:<sel>, hover:<sel>, press:<Key>, scroll-y:<px>, type:<sel>=<val>, wait:<ms>, scroll:<sel>")
    p_ui.add_argument("--mobile-action", action="append", help="Inline UI action executed only in Mobile 375px fresh context")
    p_ui.add_argument("--desktop-action", action="append", help="Inline UI action executed only in Desktop 1440px fresh context")
    p_ui.add_argument("--flow", help="Path to reusable async JS flow module (e.g. evidence/.probes/ux_flow.js) executed inside each fresh CDP context")
    p_ui.add_argument("--action-viewport", type=int, help="Viewport width for --single-load actions (default: 1440)")
    p_ui.add_argument("--assert-no-reload", action="store_true", help="Assert page does not trigger an unintended hard reload during actions/flow")
    p_ui.add_argument("--assert-scroll-preserved", action="store_true", help="Assert window.scrollY stays within +/-20px after open/close modal actions")
    p_ui.add_argument("--expect-text", action="append", help="Assert observable UI text after actions/flow: <selector>=<substring> (repeatable)")
    p_ui.add_argument("--expect-visible", action="append", help="Assert selector is rendered visibly after actions/flow (repeatable)")
    p_ui.add_argument("--expect-absent", action="append", help="Assert selector is absent/hidden (zero ghost UI on empty-data/live-isolation checks; repeatable)")
    p_ui.add_argument("--expect-hidden", action="append", help="Alias for --expect-absent: assert selector is hidden/closed after actions")
    p_ui.add_argument("--expect-event", action="append", help="Assert window.dataLayer/GA4 event name[:count] (repeatable; prefix load: for initial page-load events)")
    p_ui.add_argument("--compare-live", action="store_true", help="Force Live baseline diff (auto-runs on clean Live session when preview hits console/img/overflow issues)")
    p_ui.add_argument("--no-auto-live-diff", action="store_true", help="Disable automatic Live baseline diff on preview issues")
    p_ui.add_argument("--live-url", help="Explicit Live URL for baseline diff (default: strips preview_theme_id params)")
    p_ui.add_argument("--strict-a11y", action="store_true", help="Fail exit code on touch target (<44px) or high CLS (>0.25) warnings")
    p_ui.add_argument("--strict-console", action="store_true", help="Fail exit code on third-party/App Proxy network warnings")
    p_ui.add_argument("--order", help="Spatial order assertion e.g. '.a above .b'")
    p_ui.add_argument("--nowrap", help="Selector for single-row packing check")
    p_ui.add_argument("--count", type=int, help="Expected count for --nowrap")
    p_ui.add_argument("--single-line", help="Selector for single-line check")
    p_ui.add_argument("--visible-in-viewport", help="Selector for immediate viewport bounds assertion")
    p_ui.add_argument("--dual-context", action="store_true", help="Backward-compatible flag (Dual-Fresh 375px + 1440px is now default)")
    p_ui.add_argument("--tmp-profile", action="store_true", help="Force isolated throwaway BROWSER_TMP_PROFILE=1 session (default on --mode live)")
    p_ui.add_argument("--persistent-profile", action="store_true", help="Keep persistent .browser/profile on --mode live (for authenticated B2B checks; strips preview cookies only)")
    p_ui.add_argument("--snapshot", action="store_true", help="Capture compact pure-CDP a11y snapshot with @eN refs via repo-browser-session core")
    p_ui.add_argument("--annotate", action="store_true", help="Draw @eN bounding-box labels onto captured screenshots via repo-browser-session core")

    p_perf = sub.add_parser("check-perf", help="Profile Web Vitals/leak, CLI/container latency (p50/p95/p99), bundle/image size, & Docker resources")
    p_perf.add_argument("task", help="Task ID or directory path")
    p_perf.add_argument("url", nargs="?", help="Optional positional target URL for Web Vitals / Leak profiling")
    p_perf.add_argument("--repo", help="Target repository directory")
    p_perf.add_argument("--label", default="default", help="Receipt filename label")
    p_perf.add_argument("--url", dest="url_flag", help="Target URL for Web Vitals / Waterfall / Leak CDP profiling")
    p_perf.add_argument("--baseline-url", help="Explicit baseline URL for before/after delta")
    p_perf.add_argument("--compare-live", action="store_true", help="Compare preview URL against clean Live URL")
    p_perf.add_argument("--cdp", help="Explicit CDP URL or port")
    p_perf.add_argument("--viewport", type=int, default=1440, help="Viewport width for Web Vitals")
    p_perf.add_argument("--cache-mode", default="first-visit", choices=["first-visit", "repeat-visitor"], help="Browser cache mode (default: first-visit = clearBrowserCache, warm CDN)")
    p_perf.add_argument("--mobile-throttle", action="store_true", help="Emulate Mobile 4x CPU + 4G network throttling")
    p_perf.add_argument("--block-third-party", action="store_true", help="Block 3rd-party scripts to isolate 1st-party performance")
    p_perf.add_argument("--runs", type=int, default=3, help="Measured runs")
    p_perf.add_argument("--warmup", type=int, default=1, help="Warmup runs discarded")
    p_perf.add_argument("--leak-cycles", type=int, default=0, help="K-cycle GC heap/listener leak probe in browser")
    p_perf.add_argument("--action", action="append", help="Action to repeat per leak cycle")
    p_perf.add_argument("--cmd", help="Command/script to micro-benchmark (host or --docker-service)")
    p_perf.add_argument("--baseline-cmd", help="Optional baseline command for p95 regression comparison")
    p_perf.add_argument("--max-p95-regression-pct", type=float, default=15.0, help="Max allowed p95 regression %%")
    p_perf.add_argument("--docker-service", help="Run --cmd inside this docker compose service")
    p_perf.add_argument("--docker-stats", action="store_true", help="Capture Docker container CPU/RAM/PID stats")
    p_perf.add_argument("--docker-container", help="Explicit Docker container name")
    p_perf.add_argument("--burst-url", help="HTTP URL to burst between before/after docker stats")
    p_perf.add_argument("--burst-requests", type=int, default=40, help="Requests in Docker burst")
    p_perf.add_argument("--concurrency", type=int, default=8, help="Parallel workers in Docker burst")
    p_perf.add_argument("--bundle", action="store_true", help="Audit build bundle / artifact size deltas vs HEAD")
    p_perf.add_argument("--artifact", action="append", help="Explicit binary/bundle path to record size")
    p_perf.add_argument("--docker-image", help="Docker image name/tag to inspect size")
    p_perf.add_argument("--max-delta-kb", type=float, default=50.0, help="Warn if any bundle grows > N KB")

    p_api = sub.add_parser("check-api", help="Verify REST/GraphQL contract, breaking-change diff, auth guard & concurrency burst")
    p_api.add_argument("task", help="Task ID or directory path")
    p_api.add_argument("url", nargs="?", help="Optional positional target endpoint URL")
    p_api.add_argument("--repo", help="Target repository directory")
    p_api.add_argument("--label", default="default", help="Receipt filename label")
    p_api.add_argument("--url", dest="url_flag", help="Target endpoint URL")
    p_api.add_argument("--method", default="GET", help="HTTP method")
    p_api.add_argument("--header", action="append", help="HTTP header 'Key: Value'")
    p_api.add_argument("--data", help="Request body string or JSON")
    p_api.add_argument("--graphql-query", help="Inline GraphQL query string")
    p_api.add_argument("--graphql-file", help="Path to .graphql query file")
    p_api.add_argument("--graphql-vars", help="JSON string of GraphQL variables")
    p_api.add_argument("--expect-status", type=int, default=200, help="Expected HTTP status code")
    p_api.add_argument("--expect-field", action="append", help="Dot-path JSON assertion")
    p_api.add_argument("--check-cache", action="store_true", help="Assert CDN/Cache headers")
    p_api.add_argument("--schema", help="Path to JSON Schema file")
    p_api.add_argument("--baseline-url", help="Baseline URL for JSON breaking-change diff")
    p_api.add_argument("--baseline-json", help="Saved baseline JSON file for breaking-change diff")
    p_api.add_argument("--probe-auth-guard", action="store_true", help="Test unauthenticated & malformed payload boundaries")
    p_api.add_argument("--auth-matrix", help="Path to JSON AuthZ/IDOR role matrix file")
    p_api.add_argument("--race-once", type=int, default=0, help="Fire N simultaneous requests via Barrier to test race conditions")
    p_api.add_argument("--race-expect-win", default="200,201", help="Comma-separated winning status codes for --race-once")
    p_api.add_argument("--race-expect-conflict", default="409,422,429", help="Comma-separated conflict status codes for --race-once")
    p_api.add_argument("--race-expect-win-count", type=int, default=1, help="Expected winning count in --race-once")
    p_api.add_argument("--gtm-live", help="Live GTM ID (GTM-XXXX) or local gtm.js file for Live-vs-Staging parity diff")
    p_api.add_argument("--gtm-staging", help="Staging GTM ID (GTM-YYYY) or local gtm.js file for Live-vs-Staging parity diff")
    p_api.add_argument("--gtm-search", help="Keyword to search across Live & Staging GTM containers")
    p_api.add_argument("--runs", type=int, default=1, help="Concurrent burst request count")
    p_api.add_argument("--warmup", type=int, default=-1, help="Warmup requests before burst (default: auto=1 when runs>=5)")
    p_api.add_argument("--concurrency", type=int, default=4, help="Parallel threads during burst")
    p_api.add_argument("--max-latency", type=float, help="Maximum latency / p95 allowed in ms")
    p_api.add_argument("--scenario", help="Path to scenario JSON/YAML file")

    p_db = sub.add_parser("check-db", help="Audit zero-downtime migrations, read-only EXPLAIN plans & Docker DB pool health")
    p_db.add_argument("task", help="Task ID or directory path")
    p_db.add_argument("--repo", help="Target repository directory")
    p_db.add_argument("--label", default="default", help="Receipt filename label")
    p_db.add_argument("--migration-file", action="append", help="Explicit migration/schema file(s)")
    p_db.add_argument("--explain", help="Read-only SELECT/WITH SQL query to run EXPLAIN")
    p_db.add_argument("--docker-container", help="Explicit Docker DB container name")
    p_db.add_argument("--docker-service", help="Docker Compose DB service name")
    p_db.add_argument("--dsn-env", help="Env var holding Postgres DSN")
    p_db.add_argument("--sqlite", help="Path to SQLite file (read-only)")
    p_db.add_argument("--max-query-ms", type=float, default=200.0, help="Max query execution threshold in ms")
    p_db.add_argument("--db-health", action="store_true", help="Inspect live DB pool & lock waits (read-only)")

    p_ho = sub.add_parser("handover", help="Auto-sync 01 Status, audit task health, extract Option A/B to evidence/changelog/, and lint")
    p_ho.add_argument("task", help="Task ID or directory path")
    p_ho.add_argument("--repo", help="Target repository directory")
    p_ho.add_argument("--out", help="Optional custom output path inside evidence/changelog/")
    p_ho.add_argument("--dry-run", action="store_true", help="Read-only health + handover lint check without writing files or mutating 01 Status")

    p_rs = sub.add_parser("restore", help="Restore task files and evidence from ~/.gemini/task-archive/")
    p_rs.add_argument("task", help="Task ID or directory path")
    p_rs.add_argument("--repo", help="Target repository directory")
    p_rs.add_argument("--force", action="store_true", help="Overwrite existing files in target task directory")

    p_st = sub.add_parser("stats", help="Measure docs size, transcript KB/hr ET, subagents, and QA reopen rate (zero LLM tokens)")
    p_st.add_argument("--days", type=int, default=14, help="Lookback window in days (default: 14)")
    p_st.add_argument("--repo", help="Optional single project/workspace directory")
    p_st.add_argument("--brain-dir", help="Optional brain directory override for transcript matching")
    p_st.add_argument("--json", action="store_true", help="Output JSON")

    p_doc = sub.add_parser("doctor", help="Self-check runtime tools, local config validity, and skill version parity")
    p_doc.add_argument("--json", action="store_true", help="Output JSON")

    args = parser.parse_args()
    handlers = {
        "init": cmd_init,
        "preflight": cmd_preflight,
        "feedback": cmd_feedback,
        "check-local": cmd_check_local,
        "check-ui": cmd_check_ui,
        "check-perf": cmd_check_perf,
        "check-api": cmd_check_api,
        "check-db": cmd_check_db,
        "handover": cmd_handover,
        "restore": cmd_restore,
        "stats": cmd_stats,
        "doctor": cmd_doctor,
    }
    sys.exit(handlers[args.command](args))


if __name__ == "__main__":
    main()

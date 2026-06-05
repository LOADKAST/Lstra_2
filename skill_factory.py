import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
import yaml
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SKILLS_DIR = Path(__file__).resolve().parent / "skills_library"
WORKSPACE_ROOT = Path(__file__).resolve().parent
DATA_DIR = WORKSPACE_ROOT / "data"
MANIFEST_PATH = DATA_DIR / "skills_manifest.json"
SANDBOX_DIR = Path(__file__).resolve().parent / "sandbox"

SKILL_LOCK = threading.RLock()

DANGEROUS_IMPORTS = {
    "os", "sys", "subprocess", "shutil", "socket", "ctypes",
    "multiprocessing", "requests", "urllib", "httpx", "http",
    "threading", "asyncio", "builtins", "importlib", "pathlib", "pickle"
}

DANGEROUS_CALLS = {
    "eval",
    "exec",
    "compile",
    "__import__",
    "open",
    "file",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _atomic_write_text(path: Path, text: str) -> None:
    with SKILL_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = Path(f"{path}.tmp")
        temp_path.write_text(text, encoding="utf-8")
        os.replace(temp_path, path)


def ensure_skill_store() -> None:
    with SKILL_LOCK:
        SKILLS_DIR.mkdir(parents=True, exist_ok=True)
        SANDBOX_DIR.mkdir(parents=True, exist_ok=True)
        if not MANIFEST_PATH.exists():
            _atomic_write_text(MANIFEST_PATH, json.dumps({}, ensure_ascii=False, indent=2, sort_keys=True))


def _load_manifest() -> Dict[str, Dict[str, Any]]:
    with SKILL_LOCK:
        ensure_skill_store()
        clean: Dict[str, Dict[str, Any]] = {}
        for yaml_path in SKILLS_DIR.glob("*.yaml"):
            try:
                with open(yaml_path, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f)
                if not isinstance(data, dict):
                    continue
                    
                skill_name = str(data.get("name", yaml_path.stem))
                clean[skill_name] = {
                    "filename": str(data.get("filename", f"{skill_name}.py")),
                    "description": str(data.get("description", "")),
                    "created_at": str(data.get("created_at", "")),
                    "last_updated": str(data.get("last_updated", "")),
                    "success_count": int(data.get("success_count", 0)),
                    "failure_count": int(data.get("failure_count", 0)),
                    "last_error": str(data.get("last_error", "")),
                    "hash": str(data.get("hash", "")),
                    "name": skill_name,
                }
            except Exception:
                continue
        return clean


def _save_manifest(manifest: Dict[str, Dict[str, Any]]) -> None:
    ensure_skill_store()
    for skill_name, data in manifest.items():
        data["name"] = skill_name
        yaml_path = SKILLS_DIR / f"{skill_name}.yaml"
        _atomic_write_text(
            yaml_path,
            yaml.dump(data, default_flow_style=False, sort_keys=False)
        )


def get_manifest_snapshot() -> Dict[str, Dict[str, Any]]:
    return _load_manifest()


def _normalize_skill_name(name: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9_\-\s]", "", name).strip().lower()
    normalized = normalized.replace("-", "_").replace(" ", "_")
    normalized = re.sub(r"_+", "_", normalized).strip("_")
    return normalized


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _validate_skill_code(code: str) -> Tuple[bool, List[str]]:
    issues: List[str] = []
    if not code.strip():
        return False, ["Skill code is empty."]

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, [f"Syntax error: {exc.msg} (line {exc.lineno})."]

    for node in ast.walk(tree):
        # --- PHASE 1 PATCH: Block Interpreter Reflection ---
        if isinstance(node, ast.Name):
            if node.id in {"__builtins__", "globals", "locals"}:
                issues.append(f"Direct access to '{node.id}' is strictly forbidden.")

        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0].lower()
                if root in DANGEROUS_IMPORTS:
                    issues.append(f"Dangerous import not allowed: {alias.name}")

        if isinstance(node, ast.ImportFrom):
            module = (node.module or "").split(".")[0].lower()
            if module in DANGEROUS_IMPORTS:
                issues.append(f"Dangerous import not allowed: {node.module}")

        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name) and target.id in {"__import__", "_original_import"}:
                    issues.append(f"Reassignment of {target.id} is not allowed.")
                elif isinstance(target, ast.Attribute) and target.attr in {"__import__", "_original_import"}:
                    issues.append(f"Reassignment of attribute {target.attr} is not allowed.")

        if isinstance(node, ast.Attribute):
            if node.attr in {"__closure__", "__globals__", "__code__", "__subclasses__", "_original_import"}:
                issues.append(f"Access to dangerous attribute {node.attr} is not allowed.")

        if isinstance(node, ast.Call):
            func_name = _call_name(node.func).lower()
            if func_name in DANGEROUS_CALLS:
                issues.append(f"Dangerous call not allowed: {func_name}(...)")
            if func_name == "getattr" and len(node.args) >= 2:
                arg = node.args[1]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    val = arg.value.lower()
                    if val in DANGEROUS_IMPORTS or val in {"__import__", "_original_import", "__closure__", "__globals__"}:
                        issues.append(f"Reflective access to dangerous name '{arg.value}' is not allowed.")
                elif isinstance(arg, ast.Str):
                    val = arg.s.lower()
                    if val in DANGEROUS_IMPORTS or val in {"__import__", "_original_import", "__closure__", "__globals__"}:
                        issues.append(f"Reflective access to dangerous name '{arg.s}' is not allowed.")

    return len(issues) == 0, issues


def _format_output(stdout: str, stderr: str) -> str:
    parts: List[str] = []
    if stdout.strip():
        parts.append(f"STDOUT:\n{stdout.rstrip()}")
    if stderr.strip():
        parts.append(f"STDERR:\n{stderr.rstrip()}")
    return "\n".join(parts).strip()


def _truncate_output(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip() + "\n...[truncated]"


def _build_skill_wrapper(skill_code: str, args: Dict[str, Any]) -> str:
    args_json = json.dumps(args, ensure_ascii=False)
    return (
        "import builtins\n"
        "import json\n\n"
        f"SKILL_ARGS = {args_json}\n\n"
        f"{skill_code}\n\n"
        "if 'run' in globals() and callable(globals()['run']):\n"
        "    _skill_result = globals()['run'](SKILL_ARGS)\n"
        "    if _skill_result is not None:\n"
        "        if isinstance(_skill_result, (dict, list)):\n"
        "            print(json.dumps(_skill_result, ensure_ascii=False))\n"
        "        else:\n"
        "            print(str(_skill_result))\n"
    )


def _execute_skill_code(
    skill_code: str,
    args: Optional[Dict[str, Any]] = None,
    *,
    timeout_seconds: int = 10,
) -> Tuple[int, str, str]:
    ensure_skill_store()
    wrapper = _build_skill_wrapper(skill_code, args or {})
    script_path = SANDBOX_DIR / f"skill_exec_{uuid.uuid4().hex}.py"
    script_path.write_text(wrapper, encoding="utf-8")

    try:
        child_env = dict(os.environ)
        child_env["PYTHONIOENCODING"] = "utf-8"
        child_env["PYTHONUTF8"] = "1"
        child_env["PYTHONPATH"] = os.pathsep.join(
            [str(WORKSPACE_ROOT), child_env.get("PYTHONPATH", "")]
        ).strip(os.pathsep)

        result = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=str(SANDBOX_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=child_env,
            check=False,
            timeout=timeout_seconds,
        )
        return result.returncode, result.stdout or "", result.stderr or ""
    except subprocess.TimeoutExpired as exc:
        stdout = "" if exc.stdout is None else str(exc.stdout)
        stderr = "" if exc.stderr is None else str(exc.stderr)
        return 124, stdout, f"Execution timed out after {timeout_seconds} seconds.\n{stderr}".strip()
    except OSError as exc:
        return 127, "", f"Execution failed: {exc}"
    finally:
        try:
            script_path.unlink(missing_ok=True)
        except OSError:
            pass


def save_skill(name: str, description: str, code: str) -> Tuple[bool, str]:
    with SKILL_LOCK:
        ensure_skill_store()
        skill_name = _normalize_skill_name(name)
        if not skill_name:
            return False, "Invalid skill name. Use letters, numbers, spaces, dashes, or underscores."
    
        valid, issues = _validate_skill_code(code)
        if not valid:
            bullets = "\n".join(f"- {issue}" for issue in issues)
            return False, f"Skill validation failed:\n{bullets}"
    
        dry_run_rc, dry_run_stdout, dry_run_stderr = _execute_skill_code(code, {}, timeout_seconds=8)
        if dry_run_rc != 0:
            output = _format_output(dry_run_stdout, dry_run_stderr)
            return False, _truncate_output(
                f"Skill dry-run failed (exit {dry_run_rc}).\n{output or '(no output)'}",
                1200,
            )
    
        skill_filename = f"{skill_name}.py"
        skill_path = SKILLS_DIR / skill_filename
        
        # Use atomic write for the .py file as well
        _atomic_write_text(skill_path, code)
    
        manifest = _load_manifest()
        existing = manifest.get(skill_name, {})
        now = _utc_now_iso()
        manifest[skill_name] = {
            "filename": skill_filename,
            "description": description.strip(),
            "created_at": str(existing.get("created_at", now)) or now,
            "last_updated": now,
            "success_count": int(existing.get("success_count", 0)) if str(existing.get("success_count", "0")).isdigit() else 0,
            "failure_count": int(existing.get("failure_count", 0)) if str(existing.get("failure_count", "0")).isdigit() else 0,
            "last_error": "",
            "hash": hashlib.sha256(code.encode("utf-8")).hexdigest(),
        }
        _save_manifest(manifest)
    
        return True, f"Saved skill '{skill_name}' to skills_library/{skill_filename}."


def list_skills(max_items: int = 20) -> str:
    manifest = _load_manifest()
    if not manifest:
        return "(none)"

    lines: List[str] = []
    sorted_items = sorted(manifest.items(), key=lambda item: item[0])
    for idx, (skill_name, entry) in enumerate(sorted_items[:max_items], start=1):
        description = str(entry.get("description", "")).strip() or "No description"
        lines.append(f"{idx}. {skill_name}(args_json) - {description}")

    remaining = len(sorted_items) - max_items
    if remaining > 0:
        lines.append(f"... and {remaining} more")

    return "\n".join(lines)


def _resolve_skill_name(name: str, manifest: Dict[str, Dict[str, Any]]) -> Optional[str]:
    direct = name.strip()
    if direct in manifest:
        return direct

    normalized = _normalize_skill_name(name)
    if normalized in manifest:
        return normalized

    return None


def run_skill(
    name: str,
    args: Optional[Dict[str, Any]] = None,
    *,
    timeout_seconds: int = 10,
    max_output_chars: int = 2000,
) -> str:
    manifest = _load_manifest()
    if not manifest:
        return "No saved skills found. Use /save_skill to register one."

    resolved_name = _resolve_skill_name(name, manifest)
    if not resolved_name:
        return f"Skill '{name}' not found. Use /skills to inspect available skills."

    entry = manifest[resolved_name]
    filename = str(entry.get("filename", f"{resolved_name}.py")).strip() or f"{resolved_name}.py"
    skill_path = SKILLS_DIR / filename

    if not skill_path.exists():
        entry["failure_count"] = int(entry.get("failure_count", 0)) + 1
        entry["last_error"] = f"Skill file missing: {filename}"
        entry["last_updated"] = _utc_now_iso()
        manifest[resolved_name] = entry
        _save_manifest(manifest)
        return entry["last_error"]

    # --- PHASE 1 PATCH: Thread-Safe Reads ---
    try:
        with SKILL_LOCK:
            skill_code = skill_path.read_text(encoding="utf-8")
    except OSError as exc:
        with SKILL_LOCK:
            entry["failure_count"] = int(entry.get("failure_count", 0)) + 1
            entry["last_error"] = f"Failed to read skill '{resolved_name}': {exc}"
            entry["last_updated"] = _utc_now_iso()
            manifest[resolved_name] = entry
            _save_manifest(manifest)
        return entry["last_error"]

    return_code, stdout, stderr = _execute_skill_code(
        skill_code,
        args or {},
        timeout_seconds=timeout_seconds,
    )
    formatted = _format_output(stdout, stderr)

    if return_code == 0:
        entry["success_count"] = int(entry.get("success_count", 0)) + 1
        entry["last_error"] = ""
        entry["last_updated"] = _utc_now_iso()
        manifest[resolved_name] = entry
        _save_manifest(manifest)
        return _truncate_output(formatted or "Skill executed successfully with no output.", max_output_chars)

    entry["failure_count"] = int(entry.get("failure_count", 0)) + 1
    entry["last_error"] = _truncate_output(
        f"Skill failed (exit {return_code}).\n{formatted or '(no output)'}",
        600,
    )
    entry["last_updated"] = _utc_now_iso()
    manifest[resolved_name] = entry
    _save_manifest(manifest)

    return _truncate_output(entry["last_error"], max_output_chars)

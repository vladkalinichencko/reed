#!/usr/bin/env python3
"""Generic Swift (+ optional Python) living-system flow extractor & commit diff engine.

Works on any Swift repository without project-specific configuration:
  python3 arch/flow.py [--root <repo>] [--out <html-path>] [--open]
  python3 arch/flow.py --diff <commit-or-range> [--open]
  python3 arch/flow.py --diff working [--open]

Parses all Swift files in one batch `xcrun swiftc -dump-parse` pass, auto-discovers
stored state fields, property types, entry triggers, living runtime processes, and
real AST cross-process buses, and optionally contrasts any git commit or range.
"""

from __future__ import annotations

import argparse
import ast
import difflib
import json
import re
import subprocess
import sys
from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

ARCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = ARCH_DIR.parent
if str(ARCH_DIR) not in sys.path:
    sys.path.insert(0, str(ARCH_DIR))

from flow_ast import (  # noqa: E402
    HTTP_METHOD_RE,
    HTTP_PATH_RE,
    SExpr,
    _extract_param_types,
    _format_type_node,
    _iter_swift_members,
    _norm_http_path,
    _parse_py_block,
    _parse_sexpr,
    _parse_swift_block,
    _tokenize_sexpr,
)
from swift_ast import (  # noqa: E402
    _parse_single_file_ast,
    classify_type_role,
    module_for_swift_path,
)

SKIP_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".build",
        ".swiftpm",
        ".venv",
        "venv",
        "DerivedData",
        "Build",
        "Pods",
        "Carthage",
        "Vendor",
        "ThirdParty",
        "External",
        "Checkouts",
        "Submodules",
        "node_modules",
        "__pycache__",
        "Tests",
        "UITests",
        "Fixtures",
        "Snapshots",
        "Mocks",
    }
)

SEMANTIC_PALETTE: dict[str, dict[str, str]] = {
    "action": {"label": "Action", "color": "#A78BFA"},
    "jobs": {"label": "Data / Model", "color": "#34D399"},
    "phase": {"label": "State / Phase", "color": "#2DD4BF"},
    "id": {"label": "ID / Key", "color": "#60A5FA"},
    "task": {"label": "Task / Async", "color": "#FBBF24"},
    "io": {"label": "IO / Network", "color": "#FB923C"},
    "error": {"label": "Error", "color": "#F87171"},
    "scalar": {"label": "Scalar", "color": "#94A3B8"},
}

IDENT_RE = re.compile(r"\b[a-z_][A-Za-z0-9_]*\b")
LET_BIND_RE = re.compile(r"\b(?:let|var)\s+([a-z_][A-Za-z0-9_]*)")
PROP_TYPE_RE = re.compile(r":\s*(?:@[\w()]+\s+)*(?:any\s+|some\s+)?(?:\[\s*)?([A-Z][A-Za-z0-9_]*)")
CALL_ENUM_TRIGGER_RE = re.compile(
    r"\b([a-z_][A-Za-z0-9_]*)\.(send|dispatch|handle|trigger)\(\s*\.([A-Za-z_][A-Za-z0-9_]*)"
)

SWIFT_KEYWORDS: frozenset[str] = frozenset(
    {
        "let",
        "var",
        "if",
        "else",
        "guard",
        "switch",
        "case",
        "default",
        "for",
        "in",
        "where",
        "while",
        "repeat",
        "do",
        "try",
        "catch",
        "throw",
        "throws",
        "async",
        "await",
        "return",
        "break",
        "continue",
        "true",
        "false",
        "nil",
        "self",
        "Self",
        "super",
        "init",
        "func",
        "struct",
        "class",
        "enum",
        "actor",
        "protocol",
        "extension",
        "private",
        "public",
        "internal",
        "fileprivate",
        "static",
        "mutating",
        "weak",
        "unowned",
        "some",
        "any",
        "is",
        "as",
        "inout",
        "None",
        "True",
        "False",
        "and",
        "or",
        "not",
        "with",
        "def",
        "pass",
        "raise",
        "except",
        "finally",
        "lambda",
        "from",
        "import",
    }
)

ENTRY_METHOD_BONUS: dict[str, int] = {
    "send": 36,
    "dispatch": 34,
    "handleScenePhase": 34,
    "runSync": 34,
    "apply": 30,
    "run": 24,
    "fetchAndPlayFromServer": 26,
    "perform": 20,
    "sync": 22,
    "start": 18,
    "execute": 18,
    "load": 14,
    "save": 12,
    "_run": 28,
    "_publish_to_library": 24,
}


def default_output_path(root: Path) -> Path:
    if (root / "App" / "REED.xcodeproj").exists():
        return Path.home() / "Library" / "Application Support" / "REED" / "arch" / "flow.html"
    return Path.home() / "Library" / "Application Support" / root.name / "flow.html"


def discover_repo_swift_files(root: Path, include_paths: list[str] | None = None) -> list[str]:
    if include_paths is not None:
        return sorted(p for p in include_paths if (root / p).exists())
    found: list[str] = []
    for path in root.rglob("*.swift"):
        rel_parts = path.relative_to(root).parts
        if any(part in SKIP_DIRS or part.endswith(("Tests", "UITests", ".xcodeproj", ".xcworkspace")) for part in rel_parts[:-1]):
            continue
        name = path.name
        if name.endswith(("Tests.swift", "Test.swift", "Package.swift")) or name == "Package.swift":
            continue
        found.append(str(path.relative_to(root)))
    return sorted(found)


def discover_repo_python_files(root: Path) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for candidate_dir in ("server", "backend", "api"):
        base = root / candidate_dir
        if not base.is_dir():
            continue
        for path in sorted(base.glob("*.py")):
            if path.name.startswith(("test_", "_")) or path.name.endswith("_test.py") or path.name == "conftest.py":
                continue
            found.append((path.stem, str(path.relative_to(root))))
    return found


def semantic_category(name: str, type_name: str = "") -> str:
    low_n = name.lower()
    low_t = type_name.lower()
    if "error" in low_t or "issue" in low_t or "error" in low_n or "fail" in low_n:
        return "error"
    if "action" in low_t or "action" in low_n or "event" in low_n or "intent" in low_n:
        return "action"
    if (
        "connection" in low_t
        or "url" in low_t
        or "request" in low_t
        or "server" in low_n
        or "connection" in low_n
        or "client" in low_n
        or "request" in low_n
        or "delivery" in low_n
        or "response" in low_n
        or "path" in low_n
        or "folder" in low_n
        or "cloud" in low_n
    ):
        return "io"
    if (
        "task" in low_t
        or "task" in low_n
        or "running" in low_n
        or "clock" in low_t
        or "duration" in low_t
        or "instant" in low_t
        or "deadline" in low_n
        or "delay" in low_n
        or "audio" in low_n
        or "player" in low_n
    ):
        return "task"
    if (
        "job" in low_t
        or "job" in low_n
        or "snapshot" in low_n
        or "article" in low_n
        or "item" in low_n
        or "package" in low_n
        or "removed" in low_n
        or "candidate" in low_n
        or "document" in low_n
        or "result" in low_n
        or "batch" in low_n
    ):
        return "jobs"
    if (
        "phase" in low_t
        or "step" in low_t
        or "state" in low_t
        or "outcome" in low_n
        or "phase" in low_n
        or "step" in low_n
        or "state" in low_n
        or "progress" in low_n
        or "visible" in low_n
    ):
        return "phase"
    if (
        low_n == "id"
        or low_n.endswith("id")
        or "uuid" in low_t
        or "key" in low_n
        or "query" in low_n
        or "index" in low_n
        or "cursor" in low_n
        or "piece" in low_n
    ):
        return "id"
    return "scalar"


def _unpack_var_names(raw: str) -> list[str]:
    out: list[str] = []
    for tok in IDENT_RE.findall(raw):
        if tok not in SWIFT_KEYWORDS and tok != "_" and tok not in out:
            out.append(tok)
    return out


def _fmt_expr(expr: dict[str, Any] | None) -> str:
    if not expr:
        return ""
    k = expr.get("kind")
    if k == "ref":
        return str(expr.get("name") or "")
    if k == "literal":
        val = str(expr.get("value") or "")
        return f'"{val}"' if expr.get("litKind") == "string" else val
    if k == "field":
        base = _fmt_expr(expr.get("base"))
        fld = str(expr.get("field") or "")
        return f"{base}.{fld}" if base else f".{fld}"
    if k == "unary":
        return f"{expr.get('op', '')}{_fmt_expr(expr.get('arg'))}"
    if k == "binary":
        return f"{_fmt_expr(expr.get('left'))} {expr.get('op', '')} {_fmt_expr(expr.get('right'))}"
    if k == "await":
        return _fmt_expr(expr.get("arg"))
    if k == "try":
        return _fmt_expr(expr.get("arg"))
    if k == "call":
        callee = _fmt_expr(expr.get("callee"))
        args = []
        for a in expr.get("args") or []:
            lbl = a.get("label") or ""
            v = _fmt_expr(a.get("value"))
            args.append(f"{lbl}: {v}" if lbl else v)
        return f"{callee}({', '.join(args)})"
    if k == "match":
        pat = str(expr.get("pattern") or "")
        binds = expr.get("bindings") or []
        return f".{pat}({', '.join(binds)})" if binds else f".{pat}"
    if k == "ternary":
        return f"{_fmt_expr(expr.get('cond'))} ? {_fmt_expr(expr.get('then'))} : {_fmt_expr(expr.get('else'))}"
    if k == "array":
        return "[" + ", ".join(_fmt_expr(x) for x in (expr.get("items") or [])) + "]"
    return str(expr.get("name") or expr.get("value") or "")


def _collect_expr_refs(
    expr: dict[str, Any] | None,
    uses: list[str],
    calls: list[dict[str, Any]],
) -> None:
    if not isinstance(expr, dict):
        return
    k = expr.get("kind")
    if k == "ref":
        name = str(expr.get("name") or "")
        if name and name not in SWIFT_KEYWORDS and not name[0].isupper():
            uses.append(name)
        return
    if k == "field":
        base = expr.get("base")
        if isinstance(base, dict) and base.get("kind") == "ref" and base.get("name") == "self":
            fld = str(expr.get("field") or "")
            if fld and fld not in SWIFT_KEYWORDS:
                uses.append(fld)
            return
        _collect_expr_refs(base, uses, calls)
        return
    if k == "call":
        callee = expr.get("callee")
        callee_str = _fmt_expr(callee)
        if isinstance(callee, dict) and callee.get("kind") == "field":
            _collect_expr_refs(callee.get("base"), uses, calls)
        arg_entries: list[dict[str, Any]] = []
        for a in expr.get("args") or []:
            arg_vars: list[str] = []
            _collect_expr_refs(a.get("value"), arg_vars, calls)
            uses.extend(arg_vars)
            arg_entries.append({"label": str(a.get("label") or ""), "vars": list(dict.fromkeys(arg_vars))})
        calls.append({"raw": callee_str, "args": arg_entries})
        return
    if k in ("await", "try", "unary"):
        _collect_expr_refs(expr.get("arg"), uses, calls)
        return
    if k == "binary":
        _collect_expr_refs(expr.get("left"), uses, calls)
        _collect_expr_refs(expr.get("right"), uses, calls)
        return
    if k == "ternary":
        _collect_expr_refs(expr.get("cond"), uses, calls)
        _collect_expr_refs(expr.get("then"), uses, calls)
        _collect_expr_refs(expr.get("else"), uses, calls)
        return
    if k == "array":
        for item in expr.get("items") or []:
            _collect_expr_refs(item, uses, calls)
        return
    if k == "match":
        _collect_expr_refs(expr.get("value"), uses, calls)
        return
    if k == "closure":
        _collect_expr_refs(expr.get("body"), uses, calls)


def _collect_stmt_refs_shallow(
    stmt: dict[str, Any],
    uses: list[str],
    calls: list[dict[str, Any]],
) -> None:
    for key in ("value", "cond", "iter", "subject"):
        val = stmt.get(key)
        if isinstance(val, dict):
            _collect_expr_refs(val, uses, calls)
    for key in ("body", "then", "else", "try", "closureBody"):
        for ch in stmt.get(key) or []:
            if isinstance(ch, dict):
                _collect_stmt_refs_shallow(ch, uses, calls)


def _resolve_callee(
    raw: str,
    owner: str,
    functions: dict[str, dict[str, Any]],
    param_names: set[str],
    field_types: dict[str, dict[str, str]],
    global_prop_types: dict[str, set[str]],
    protocol_impls: dict[str, set[str]],
) -> str | None:
    cleaned = raw.strip()
    if not cleaned or cleaned.startswith("."):
        return None
    cleaned = cleaned.removeprefix("self.")
    if cleaned.startswith("Self."):
        cleaned = f"{owner}.{cleaned[5:]}"
    if cleaned in param_names:
        return None
    candidates: list[str] = []
    if "." in cleaned:
        head, tail = cleaned.rsplit(".", 1)
        last_head = head.rsplit(".", 1)[-1]
        inferred_types: list[str] = []
        owner_field_type = field_types.get(owner, {}).get(last_head)
        if owner_field_type:
            inferred_types.append(owner_field_type)
        inferred_types.extend(sorted(global_prop_types.get(last_head, ())))
        expanded_types: list[str] = []
        for t in inferred_types:
            if t not in expanded_types:
                expanded_types.append(t)
            for impl in sorted(protocol_impls.get(t, ())):
                if impl not in expanded_types:
                    expanded_types.append(impl)
        candidates.extend(f"{t}.{tail}" for t in expanded_types)
        candidates.extend([f"{last_head}.{tail}", cleaned, f"py:{cleaned}"])
    else:
        candidates.extend([f"{owner}.{cleaned}", f"global.{cleaned}", cleaned, f"py:{cleaned}"])
    for cand in candidates:
        if cand in functions:
            return cand
    return None


def _is_trivial_wrapper(
    fn: dict[str, Any],
    functions: dict[str, dict[str, Any]],
    field_types: dict[str, dict[str, str]],
    global_prop_types: dict[str, set[str]],
    protocol_impls: dict[str, set[str]],
) -> str | None:
    body = fn.get("body") or []
    if not body or len(body) > 3:
        return None
    param_names = {p["name"] for p in fn.get("params") or []}
    targets: list[str] = []
    for st in body:
        if st.get("kind") not in ("call", "return"):
            return None
        calls: list[dict[str, Any]] = []
        refs: list[str] = []
        _collect_expr_refs(st.get("value"), refs, calls)
        for c in calls:
            res = _resolve_callee(
                c["raw"],
                fn.get("owner", ""),
                functions,
                param_names,
                field_types,
                global_prop_types,
                protocol_impls,
            )
            if res and res != fn["id"]:
                targets.append(res)
    unique = list(dict.fromkeys(targets))
    return unique[0] if len(unique) == 1 else None


def _read_src_slice(src_map: dict[str, str], line: int) -> str:
    if line <= 0:
        return ""
    first = (src_map.get(str(line)) or "").strip()
    if first.endswith("{") and len(first) <= 28:
        nxt = (src_map.get(str(line + 1)) or "").strip()
        if nxt and nxt != "}":
            return f"{first} {nxt}"
    return first


def _extract_src_header(src_map: dict[str, str], line: int) -> str:
    if line <= 0:
        return ""
    chunks: list[str] = []
    for ln in range(line, line + 5):
        raw = (src_map.get(str(ln)) or "").strip()
        if not raw:
            break
        chunks.append(raw)
        if raw.endswith(("{", ":")):
            break
    return " ".join(chunks).removesuffix("{").strip()


def _clean_case_label(raw_label: str, src_map: dict[str, str], case_body: list[dict[str, Any]]) -> str:
    first_line = int(case_body[0].get("line") or 0) if case_body else 0
    if first_line > 1:
        for ln in range(first_line - 1, max(0, first_line - 5), -1):
            s = (src_map.get(str(ln)) or "").strip()
            if s.startswith("case ") or s == "default:":
                cleaned = s.removeprefix("case ").removesuffix(":").replace("let ", "").strip()
                if cleaned:
                    return cleaned
    return raw_label or "case"


def _is_log_or_local_fn_stmt(raw_src: str) -> bool:
    s = raw_src.strip()
    if s.startswith(("func ", "private func ")):
        return True
    return ".log(" in s or "Logger(" in s or "logLocalState(" in s


def _short_op_label(
    kind: str,
    stmt: dict[str, Any],
    raw_src: str,
    defs: list[dict[str, Any]],
    resolved_calls: list[dict[str, Any]],
) -> str:
    http_badge = next((c["http"] for c in resolved_calls if c.get("http")), None)
    if http_badge:
        return http_badge

    if kind == "bind":
        val = stmt.get("value")
        if val is None:
            return f"init {defs[0]['name']}" if defs else "init"
        if isinstance(val, dict) and val.get("kind") == "ref":
            return "snapshot"
        if resolved_calls:
            return resolved_calls[0]["id"].split(".")[-1]
        expr_txt = _fmt_expr(val)
        if expr_txt.startswith("retrying(") and "download_video" in raw_src:
            return "retry download_video"
        m = re.match(r"^(?:[A-Za-z0-9_]+\.)*([A-Za-z_][A-Za-z0-9_]*)\s*\(", expr_txt)
        if m:
            inner = m.group(1)
            if inner == "retrying":
                m2 = re.search(r"lambda[^:]*:\s*([A-Za-z_][A-Za-z0-9_]*)\s*\(", raw_src)
                if m2:
                    return f"retry {m2.group(1)}"
            return inner
        if defs and expr_txt in ("true", "false", "[]", "{}", "0", '""', '"None"', "None", '"[…]"', "[…]", '"{…}"', "{…}"):
            clean_rhs = expr_txt.strip('"')
            return f"{defs[0]['name']} = {clean_rhs}"[:28]
        return expr_txt[:28] if expr_txt else (defs[0]["name"] if defs else "bind")

    if kind == "assign":
        val = stmt.get("value")
        expr_txt = _fmt_expr(val)
        m_fld = re.match(r"^(?:self\.)?[A-Za-z_][A-Za-z0-9_]*\.([A-Za-z_][A-Za-z0-9_]*)\s*=", raw_src)
        if m_fld and not resolved_calls:
            rhs = expr_txt[:18] if expr_txt else "set"
            return f".{m_fld.group(1)} = {rhs}"
        if expr_txt == "nil":
            return "clear"
        if expr_txt in ("true", "false"):
            return f"= {expr_txt}"
        if expr_txt.startswith('"') and expr_txt.endswith('"'):
            return f"= {expr_txt}"
        if "Task" in raw_src and resolved_calls:
            return f"spawn {resolved_calls[0]['id'].split('.')[-1]}"
        if resolved_calls:
            return resolved_calls[0]["id"].split(".")[-1]
        if isinstance(val, dict) and val.get("kind") == "ref":
            return "set"
        m = re.match(r"^(?:[A-Za-z0-9_]+\.)*([A-Za-z_][A-Za-z0-9_]*)\s*\(", expr_txt)
        if m:
            return m.group(1)
        return f"= {expr_txt[:20]}" if expr_txt else "set"

    if kind == "guard":
        cond = stmt.get("cond")
        if isinstance(cond, dict) and cond.get("kind") == "binary":
            op = str(cond.get("op") or "")
            if op == "!=":
                return "≠"
            if op in ("==", "<", ">", "<=", ">="):
                return op
        if defs:
            return " & ".join(d["name"] for d in defs[:2]) + "?"
        if "isEmpty" in raw_src:
            return "not empty" if "!" in raw_src else "empty"
        if "!= nil" in raw_src:
            return "exists"
        if resolved_calls:
            return resolved_calls[0]["id"].split(".")[-1] + "?"
        return "check"

    if kind == "for":
        v = str(stmt.get("var") or "item").strip("()")
        if "contains" in raw_src and "!" in raw_src:
            return f"each removed {v}" if v != "removed" else "each removed"
        return f"each {v[:18]}"

    if kind == "while":
        cond = stmt.get("cond")
        if isinstance(cond, dict) and cond.get("kind") == "match" and cond.get("pattern"):
            return f"while .{cond['pattern']}"
        return "while"

    if kind == "if":
        if defs:
            return " & ".join(d["name"] for d in defs[:2]) + "?"
        cond_txt = _fmt_expr(stmt.get("cond"))
        if cond_txt and len(cond_txt) <= 34:
            return cond_txt
        if "isEmpty" in raw_src:
            return "not empty" if "!" in raw_src else "empty"
        if cond_txt:
            return cond_txt[:31] + "…"
        return "if"

    if kind == "switch":
        return "switch"

    if kind in ("do", "try"):
        return "try"

    if kind == "call":
        if "Task" in raw_src and resolved_calls:
            return f"spawn {resolved_calls[0]['id'].split('.')[-1]}"
        if resolved_calls:
            return resolved_calls[0]["id"].split(".")[-1]
        expr_txt = _fmt_expr(stmt.get("value"))
        m = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*\(", expr_txt)
        if m:
            return m.group(1)
        if "await " in raw_src:
            return "await"
        return expr_txt[:22] or "call"

    if kind == "return":
        if resolved_calls:
            return f"↩ {resolved_calls[0]['id'].split('.')[-1]}"
        expr_txt = _fmt_expr(stmt.get("value"))
        if not expr_txt:
            return "return"
        return f"↩ {expr_txt}" if len(expr_txt) <= 18 else "return"

    if kind in ("flow_end", "break", "continue"):
        return raw_src.strip() or "break"

    if kind == "throw":
        return "throw"

    return kind


def _normalize_stmt(
    stmt: dict[str, Any],
    owner: str,
    fn_id: str,
    src_map: dict[str, str],
    functions: dict[str, dict[str, Any]],
    wrappers: dict[str, str],
    param_names: set[str],
    state_set: set[str],
    env_types: dict[str, str],
    field_types: dict[str, dict[str, str]],
    global_prop_types: dict[str, set[str]],
    protocol_impls: dict[str, set[str]],
) -> dict[str, Any]:
    kind = str(stmt.get("kind") or "stmt")
    line = int(stmt.get("line") or 0)
    raw_src = (
        _extract_src_header(src_map, line)
        if kind in ("for", "while", "if", "guard", "switch", "do", "try", "task")
        else _read_src_slice(src_map, line)
    )

    defs: list[dict[str, Any]] = []
    mutates: list[dict[str, Any]] = []
    uses_names: list[str] = []
    raw_calls: list[dict[str, Any]] = []

    def add_def(vname: str, vtype: str = "Unknown") -> None:
        if not vname or vname in SWIFT_KEYWORDS or vname == "_":
            return
        cat = semantic_category(vname, vtype)
        env_types[vname] = vtype if vtype != "Unknown" else env_types.get(vname, "Unknown")
        if not any(d["name"] == vname for d in defs):
            defs.append({"name": vname, "type": env_types[vname], "cat": cat})

    def add_mutate(vname: str) -> None:
        if not vname or vname in SWIFT_KEYWORDS:
            return
        vtype = env_types.get(vname, "Unknown")
        cat = semantic_category(vname, vtype)
        if not any(m["name"] == vname for m in mutates):
            mutates.append({"name": vname, "type": vtype, "cat": cat, "isState": vname in state_set})

    def collect_match_bindings(expr: dict[str, Any] | None) -> None:
        if not isinstance(expr, dict):
            return
        if expr.get("kind") == "match":
            for b in expr.get("bindings") or []:
                if isinstance(b, str):
                    add_def(b, "Unknown")
        for k in ("left", "right", "arg", "cond", "value"):
            if isinstance(expr.get(k), dict):
                collect_match_bindings(expr[k])

    if kind == "bind":
        vname = str(stmt.get("name") or "")
        vtype = str(stmt.get("type") or "Unknown")
        _collect_expr_refs(stmt.get("value"), uses_names, raw_calls)
        for vn in _unpack_var_names(vname):
            add_def(vn, vtype)
    elif kind == "assign":
        target = str(stmt.get("name") or "")
        is_discard = target == "discard_assignment"
        base_target = target.split("[", 1)[0].split(".", 1)[0]
        if base_target == "self" and "." in target:
            base_target = target.split(".", 1)[1].split("[", 1)[0].split(".", 1)[0]
        if not is_discard and raw_src:
            m_lhs = re.match(r"^(?:self\.)?([a-z_][A-Za-z0-9_]*)\s*[.\[]", raw_src)
            if m_lhs and (m_lhs.group(1) in env_types or m_lhs.group(1) in state_set):
                base_target = m_lhs.group(1)
        _collect_expr_refs(stmt.get("value"), uses_names, raw_calls)
        if "[" in target and "]" in target:
            idx_part = target[target.find("[") + 1 : target.rfind("]")]
            uses_names.extend(
                tok for tok in IDENT_RE.findall(idx_part) if tok not in SWIFT_KEYWORDS and tok != base_target
            )
        if base_target and not is_discard:
            add_mutate(base_target)
    elif kind in ("guard", "if"):
        _collect_expr_refs(stmt.get("cond"), uses_names, raw_calls)
        collect_match_bindings(stmt.get("cond"))
        for m in LET_BIND_RE.finditer(raw_src):
            add_def(m.group(1), "Unknown")
    elif kind == "for":
        _collect_expr_refs(stmt.get("iter"), uses_names, raw_calls)
        if " where " in raw_src:
            where_part = raw_src.split(" where ", 1)[1]
            uses_names.extend(tok for tok in IDENT_RE.findall(where_part) if tok not in SWIFT_KEYWORDS)
        for vn in _unpack_var_names(str(stmt.get("var") or "")):
            add_def(vn, "Unknown")
    elif kind == "while":
        _collect_expr_refs(stmt.get("cond"), uses_names, raw_calls)
        collect_match_bindings(stmt.get("cond"))
        for m in LET_BIND_RE.finditer(raw_src):
            add_def(m.group(1), "Unknown")
    elif kind == "switch":
        _collect_expr_refs(stmt.get("subject"), uses_names, raw_calls)
    elif kind in ("call", "return", "throw"):
        _collect_expr_refs(stmt.get("value"), uses_names, raw_calls)
        val = stmt.get("value")
        if isinstance(val, dict) and val.get("kind") == "call":
            callee = val.get("callee") or {}
            if callee.get("kind") == "field":
                fld = str(callee.get("field") or "")
                base = callee.get("base")
                if fld in ("append", "insert", "removeAll", "remove", "removeValue", "cancel", "replace") and isinstance(base, dict) and base.get("kind") == "ref":
                    add_mutate(str(base.get("name") or ""))

    for cl_stmt in stmt.get("closureBody") or []:
        if isinstance(cl_stmt, dict):
            _collect_stmt_refs_shallow(cl_stmt, uses_names, raw_calls)

    if raw_src and "\\(" in raw_src:
        for interp in re.findall(r"\\\(([^)]+)\)", raw_src):
            uses_names.extend(
                tok for tok in IDENT_RE.findall(interp) if (tok in env_types or tok in state_set) and tok not in SWIFT_KEYWORDS
            )

    def_names = {d["name"] for d in defs}
    mut_names = {m["name"] for m in mutates}
    if not uses_names and raw_src and kind not in ("break", "continue", "do", "try", "task"):
        uses_names.extend(
            tok for tok in IDENT_RE.findall(raw_src) if (tok in env_types or tok in state_set) and tok not in def_names
        )

    uses: list[dict[str, Any]] = []
    seen_uses: set[str] = set()
    for u in uses_names:
        if u in seen_uses or u in SWIFT_KEYWORDS or u in def_names:
            continue
        if (
            u not in env_types
            and u not in state_set
            and u not in mut_names
            and raw_src
            and f".{u}" in raw_src
            and not re.search(rf"(?<![.\w]){re.escape(u)}\b", raw_src)
        ):
            continue
        seen_uses.add(u)
        utype = env_types.get(u, "Unknown")
        uses.append({"name": u, "type": utype, "cat": semantic_category(u, utype), "isState": u in state_set})

    resolved_calls: list[dict[str, Any]] = []
    seen_targets: set[str] = set()
    explicit_cid = stmt.get("calleeId")
    if isinstance(explicit_cid, str) and explicit_cid in functions and explicit_cid != fn_id:
        target_id = wrappers.get(explicit_cid, explicit_cid)
        if target_id not in seen_targets:
            seen_targets.add(target_id)
            arg_list = raw_calls[0]["args"] if raw_calls else []
            resolved_calls.append(
                {
                    "id": target_id,
                    "args": arg_list,
                    "http": functions[target_id].get("http"),
                    "httpTarget": functions[target_id].get("httpTarget"),
                }
            )
    for rc in raw_calls:
        target_id = _resolve_callee(rc["raw"], owner, functions, param_names, field_types, global_prop_types, protocol_impls)
        if not target_id or target_id == fn_id:
            continue
        target_id = wrappers.get(target_id, target_id)
        if target_id in seen_targets:
            continue
        seen_targets.add(target_id)
        resolved_calls.append(
            {
                "id": target_id,
                "args": rc["args"],
                "http": functions[target_id].get("http"),
                "httpTarget": functions[target_id].get("httpTarget"),
            }
        )

    effective_kind = "call" if (kind == "assign" and str(stmt.get("name") or "") == "discard_assignment") else ("do" if kind == "try" else kind)
    has_await = "await " in raw_src or any(
        isinstance(cl_stmt, dict) and "await" in json.dumps(cl_stmt) for cl_stmt in (stmt.get("closureBody") or [])
    )
    is_task_spawn = "Task {" in raw_src or "Task(" in raw_src
    has_http = any(c.get("http") for c in resolved_calls)
    if effective_kind in ("guard", "return", "throw", "break", "continue", "flow_end"):
        effect = "exit"
    elif effective_kind in ("for", "while", "if", "switch", "do"):
        effect = "control"
    elif effective_kind == "task" or has_http or is_task_spawn:
        effect = "io" if has_http else "async"
    elif has_await:
        effect = "async"
    elif mutates:
        effect = "state"
    else:
        effect = "pure"

    op = _short_op_label(effective_kind, stmt, raw_src, defs, resolved_calls)
    is_wire_op = bool(effective_kind == "assign" and not resolved_calls and len(mutates) == 1 and not defs)

    low_op = op.lower()
    low_src = raw_src.lower()
    sink: str | None = None
    if effective_kind == "throw":
        sink = "throw"
    elif effective_kind == "return":
        sink = "return"
    elif effective_kind not in ("for", "while", "if", "switch", "do", "guard", "flow_end", "break", "continue"):
        if has_http or (not defs and any(k in low_src for k in ("urlsession", "repeatingdrops", "download(", "upload(", ".forget("))):
            sink = "network"
        elif any(k in low_src for k in (".cancel()", "stopticking", "invalidate()", ".close()")) or low_op == "cancel":
            sink = "cancel"
        elif is_task_spawn or (not defs and any(k in low_op for k in ("spawn ", "schedule"))):
            sink = "spawn"
        elif not defs and any(k in low_op or k in low_src for k in ("save", "write", "persist", "filemanager", "moveitem", "removeitem", "publish", "mkdir")):
            sink = "disk"
        elif not defs and not mutates and any(k in low_op for k in ("show", "present", "report", "scroll", "animate", "notify", "open")):
            sink = "ui"

    node: dict[str, Any] = {
        "id": str(stmt.get("id") or f"{fn_id}:L{line}"),
        "kind": effective_kind,
        "line": line,
        "op": op,
        "src": raw_src,
        "effect": effect,
        "sink": sink,
        "isWireOp": is_wire_op,
        "defs": defs,
        "mutates": mutates,
        "uses": uses,
        "calls": resolved_calls,
    }

    recurse_args = (owner, fn_id, src_map, functions, wrappers, param_names, state_set)
    if effective_kind == "guard":
        node["elseBody"] = [
            _normalize_stmt(ch, *recurse_args, dict(env_types), field_types, global_prop_types, protocol_impls)
            for ch in (stmt.get("else") or [])
            if ch.get("kind") != "local_fn"
        ]
    elif effective_kind == "if":
        child_env = dict(env_types)
        node["thenBody"] = [
            _normalize_stmt(ch, *recurse_args, child_env, field_types, global_prop_types, protocol_impls)
            for ch in (stmt.get("then") or [])
            if ch.get("kind") != "local_fn" and not _is_log_or_local_fn_stmt(_read_src_slice(src_map, int(ch.get("line") or 0)))
        ]
        else_env = dict(env_types)
        node["elseBody"] = [
            _normalize_stmt(ch, *recurse_args, else_env, field_types, global_prop_types, protocol_impls)
            for ch in (stmt.get("else") or [])
            if ch.get("kind") != "local_fn" and not _is_log_or_local_fn_stmt(_read_src_slice(src_map, int(ch.get("line") or 0)))
        ]
    elif effective_kind == "switch":
        cases_out: list[dict[str, Any]] = []
        for c in stmt.get("cases") or []:
            case_env = dict(env_types)
            raw_cbody = c.get("body") or []
            label = _clean_case_label(str(c.get("label") or "case"), src_map, raw_cbody)
            case_defs: list[dict[str, Any]] = []
            for m in re.finditer(r"\(([^)]+)\)", label):
                for tok in _unpack_var_names(m.group(1)):
                    cat = semantic_category(tok, "Unknown")
                    case_env[tok] = "Unknown"
                    case_defs.append({"name": tok, "type": "Unknown", "cat": cat})
            cbody = [
                _normalize_stmt(ch, *recurse_args, case_env, field_types, global_prop_types, protocol_impls)
                for ch in raw_cbody
                if ch.get("kind") != "local_fn" and not _is_log_or_local_fn_stmt(_read_src_slice(src_map, int(ch.get("line") or 0)))
            ]
            cases_out.append({"label": label, "defs": case_defs, "body": cbody})
        node["cases"] = cases_out
    elif kind == "try":
        body_env = dict(env_types)
        node["body"] = [
            _normalize_stmt(ch, *recurse_args, body_env, field_types, global_prop_types, protocol_impls)
            for ch in (stmt.get("try") or [])
            if ch.get("kind") != "local_fn" and not _is_log_or_local_fn_stmt(_read_src_slice(src_map, int(ch.get("line") or 0)))
        ]
        catch_stmts: list[dict[str, Any]] = []
        for cblock in stmt.get("catches") or []:
            catch_env = dict(env_types)
            catch_env["error"] = "Error"
            catch_stmts.extend(
                _normalize_stmt(ch, *recurse_args, catch_env, field_types, global_prop_types, protocol_impls)
                for ch in cblock.get("body") or []
                if ch.get("kind") != "local_fn" and not _is_log_or_local_fn_stmt(_read_src_slice(src_map, int(ch.get("line") or 0)))
            )
        node["catchBody"] = catch_stmts
    elif effective_kind in ("for", "while", "task", "defer"):
        loop_env = dict(env_types)
        node["body"] = [
            _normalize_stmt(ch, *recurse_args, loop_env, field_types, global_prop_types, protocol_impls)
            for ch in (stmt.get("body") or [])
            if ch.get("kind") != "local_fn" and not _is_log_or_local_fn_stmt(_read_src_slice(src_map, int(ch.get("line") or 0)))
        ]

    return node


def _balance_sexpr_by_indent(lines: list[str]) -> str:
    out: list[str] = []
    depth = 0
    for line in lines:
        stripped = line.lstrip(" ")
        if stripped.startswith("("):
            expected = (len(line) - len(stripped)) // 2
            if depth > expected:
                out.append(")" * (depth - expected))
                depth = expected
        in_str = False
        esc = False
        for ch in line:
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth = max(0, depth - 1)
        out.append(line)
    if depth > 0:
        out.append(")" * depth)
    return "\n".join(out)


def _batch_dump_swift_trees(
    root: Path,
    rel_paths: list[str],
) -> tuple[
    list[tuple[str, Path, list[str], SExpr]],
    dict[str, str],
    dict[str, set[str]],
    dict[str, dict[str, str]],
    dict[str, set[str]],
    dict[str, set[str]],
]:
    if not rel_paths:
        return [], {}, {}, {}, {}, {}
    # Partition into basename-unique batches so `swiftc -dump-parse` never fails on duplicate filenames across targets
    batches: list[list[str]] = []
    batch_names: list[set[str]] = []
    for rp in rel_paths:
        bn = Path(rp).name
        placed = False
        for b, names in zip(batches, batch_names, strict=True):
            if bn not in names:
                b.append(rp)
                names.add(bn)
                placed = True
                break
        if not placed:
            batches.append([rp])
            batch_names.append({bn})

    chunks: list[tuple[str, list[str]]] = []
    for batch in batches:
        cmd = ["xcrun", "swiftc", "-swift-version", "6", "-parse-as-library", "-dump-parse", *batch]
        res = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
        combined = res.stdout if res.stdout.strip() else res.stderr
        cur_path: str | None = None
        cur_lines: list[str] = []
        for line in combined.splitlines():
            if line.startswith('(source_file "'):
                if cur_path is not None:
                    chunks.append((cur_path, cur_lines))
                end_q = line.find('"', len('(source_file "'))
                cur_path = line[len('(source_file "') : end_q]
                cur_lines = [line]
            elif cur_path is not None:
                cur_lines.append(line)
        if cur_path is not None:
            chunks.append((cur_path, cur_lines))

    trees: list[tuple[str, Path, list[str], SExpr]] = []
    type_roles: dict[str, str] = {}
    state_fields: dict[str, set[str]] = {}
    field_types: dict[str, dict[str, str]] = {}
    global_prop_types: dict[str, set[str]] = {}
    protocol_impls: dict[str, set[str]] = {}

    for rel, lines in chunks:
        full = root / rel
        if not full.exists():
            continue
        raw_text = full.read_text(encoding="utf-8")
        raw_lines = raw_text.splitlines()
        file_ir = _parse_single_file_ast(rel, lines, raw_text)
        for td in file_ir.types:
            type_roles[td.name] = classify_type_role(td)
            for inh in td.inherits:
                proto = inh.split("<", 1)[0].strip()
                if proto and proto not in ("Sendable", "Equatable", "Hashable", "Codable", "Identifiable", "View"):
                    protocol_impls.setdefault(proto, set()).add(td.name)
            sf = state_fields.setdefault(td.name, set())
            ft = field_types.setdefault(td.name, {})
            for prop in td.properties:
                if prop.is_stored and not prop.is_static and not prop.is_closure:
                    sf.add(prop.name)
                tm = PROP_TYPE_RE.search(prop.type_text)
                if tm:
                    ft[prop.name] = tm.group(1)
                    global_prop_types.setdefault(prop.name, set()).add(tm.group(1))
        for ext in file_ir.extensions:
            for inh in ext.inherits:
                proto = inh.split("<", 1)[0].strip()
                if proto and proto not in ("Sendable", "Equatable", "Hashable", "Codable", "Identifiable", "View"):
                    protocol_impls.setdefault(proto, set()).add(ext.target_name)
        tokens = _tokenize_sexpr(_balance_sexpr_by_indent(lines))
        if not tokens:
            continue
        sexpr = _parse_sexpr(tokens)
        trees.append((rel, full, raw_lines, sexpr))
    return trees, type_roles, state_fields, field_types, global_prop_types, protocol_impls


def _discover_triggers(
    swift_trees: list[tuple[str, Path, list[str], SExpr]],
    field_types: dict[str, dict[str, str]],
    global_prop_types: dict[str, set[str]],
    functions: dict[str, dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    counts: dict[str, dict[str, dict[str, Any]]] = {}
    for rel, _, raw_lines, _ in swift_trees:
        for ln, raw in enumerate(raw_lines, 1):
            for m in CALL_ENUM_TRIGGER_RE.finditer(raw):
                recv, method, case_name = m.group(1), m.group(2), m.group(3)
                cand_types: list[str] = []
                if recv in global_prop_types:
                    cand_types.extend(sorted(global_prop_types[recv]))
                for ft in field_types.values():
                    if recv in ft and ft[recv] not in cand_types:
                        cand_types.append(ft[recv])
                target_fid = next((f"{t}.{method}" for t in cand_types if f"{t}.{method}" in functions), None)
                if not target_fid:
                    continue
                bucket = counts.setdefault(target_fid, {})
                entry = bucket.setdefault(
                    case_name,
                    {
                        "case": case_name,
                        "cat": "error"
                        if any(k in case_name.lower() for k in ("delete", "cancel", "fail", "error", "remove"))
                        else (
                            "task"
                            if any(k in case_name.lower() for k in ("stop", "wait", "play", "pause"))
                            else ("jobs" if any(k in case_name.lower() for k in ("retry", "attach", "sync", "add")) else "action")
                        ),
                        "count": 0,
                        "sites": [],
                    },
                )
                entry["count"] += 1
                entry["sites"].append(f"{Path(rel).stem}:{ln}")
    out: dict[str, list[dict[str, Any]]] = {}
    for fid, cmap in counts.items():
        ranked = sorted(cmap.values(), key=lambda x: (-x["count"], x["case"]))
        out[fid] = [
            {
                "label": f".{c['case']}" + (f" ×{c['count']}" if c["count"] > 1 else ""),
                "case": c["case"],
                "cat": c["cat"],
                "count": c["count"],
                "sites": c["sites"][:6],
            }
            for c in ranked[:6]
        ]
    return out


def _human_title(fn: dict[str, Any]) -> str:
    owner = str(fn.get("owner") or "")
    name = str(fn.get("name") or "")
    if fn.get("lang") == "python":
        clean_n = name.lstrip("_").replace("_", " ").strip()
        return f"Server · {clean_n.title()}" if clean_n else owner
    clean_owner = re.sub(r"(Coordinator|Controller|Manager|ExecutionRunner)$", "", owner) or owner
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", clean_owner).strip()
    if name in ("send", "dispatch", "run", "handleScenePhase", "fetchAndPlayFromServer"):
        return spaced
    return f"{spaced} · {name}"


def _walk_calls(stmts: list[dict[str, Any]], out: list[dict[str, Any]]) -> None:
    for st in stmts:
        out.extend(st.get("calls") or [])
        for key in ("body", "thenBody", "elseBody", "catchBody"):
            if st.get(key):
                _walk_calls(st[key], out)
        for c in st.get("cases") or []:
            if c.get("body"):
                _walk_calls(c["body"], out)


def _count_stmts_and_control(stmts: list[dict[str, Any]]) -> tuple[int, int, bool]:
    total = 0
    controls = 0
    has_io = False
    for st in stmts:
        total += 1
        if st.get("kind") in ("switch", "for", "while", "if", "do", "guard"):
            controls += 1
        if st.get("effect") in ("io", "async"):
            has_io = True
        for key in ("body", "thenBody", "elseBody", "catchBody"):
            if st.get(key):
                t2, c2, io2 = _count_stmts_and_control(st[key])
                total += t2
                controls += c2
                has_io = has_io or io2
        for cs in st.get("cases") or []:
            if cs.get("body"):
                t2, c2, io2 = _count_stmts_and_control(cs["body"])
                total += t2
                controls += c2
                has_io = has_io or io2
    return total, controls, has_io


def _discover_system_graph(
    functions: dict[str, dict[str, Any]],
    triggers_by_fn: dict[str, list[dict[str, Any]]],
    max_processes: int = 10,
    forced_fids: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    direct_calls: dict[str, list[dict[str, Any]]] = {}
    inbound_count: dict[str, int] = {}
    for fid, fn in functions.items():
        calls: list[dict[str, Any]] = []
        _walk_calls(fn["body"], calls)
        if fn.get("httpTarget") and fn["httpTarget"] in functions:
            calls.append({"id": fn["httpTarget"], "http": fn.get("http")})
        direct_calls[fid] = calls
        for c in calls:
            tid = c["id"]
            if tid in functions and tid != fid:
                inbound_count[tid] = inbound_count.get(tid, 0) + 1

    def reachable_set(start: str, stop_at: set[str] | None = None) -> set[str]:
        seen: set[str] = set()
        q: deque[str] = deque([start])
        while q:
            cur = q.popleft()
            for c in direct_calls.get(cur, ()):
                nxt = c["id"]
                if nxt not in functions or nxt == start or nxt in seen:
                    continue
                seen.add(nxt)
                if stop_at and nxt in stop_at:
                    continue
                q.append(nxt)
        return seen

    scored: list[tuple[float, str]] = []
    for fid, fn in functions.items():
        role = str(fn.get("role") or "")
        owner = str(fn.get("owner") or "")
        name = str(fn.get("name") or "")
        if role == "View" or owner.endswith(("View", "Cell", "Row", "Card", "Button", "Sheet", "Screen", "Modifier")):
            continue
        if name.startswith(("format", "describe", "make", "layout", "draw", "color", "font", "style")):
            continue
        total_stmts, controls, has_io = _count_stmts_and_control(fn["body"])
        if total_stmts < 3 and not triggers_by_fn.get(fid):
            continue
        reach = reachable_set(fid)
        trig_bonus = len(triggers_by_fn.get(fid, ())) * 14
        method_bonus = ENTRY_METHOD_BONUS.get(name, 0)
        role_bonus = 24 if role == "Flow" else (10 if role == "Adapter" else (16 if fn.get("lang") == "python" else 0))
        io_bonus = 8 if has_io else 0
        # Penalize deeply private leaves called only from one parent in the same owner
        score = (
            trig_bonus
            + method_bonus
            + role_bonus
            + io_bonus
            + min(total_stmts, 22) * 1.4
            + min(controls, 8) * 3.0
            + min(len(reach), 25) * 1.8
        )
        scored.append((score, fid))

    scored.sort(key=lambda x: (-x[0], x[1]))

    selected_fids: list[str] = []
    owner_counts: dict[str, int] = {}

    if forced_fids:
        for fid in sorted(forced_fids):
            if fid in functions and fid not in selected_fids:
                selected_fids.append(fid)
                ow = functions[fid]["owner"]
                owner_counts[ow] = owner_counts.get(ow, 0) + 1

    # Reserve up to 2 slots for live Python backend flows if present
    py_candidates = [fid for _, fid in scored if functions[fid].get("lang") == "python"]
    swift_candidates = [fid for _, fid in scored if functions[fid].get("lang") != "python"]

    swift_limit = max(2, max_processes - min(2, len(py_candidates)))
    for fid in swift_candidates:
        if len(selected_fids) >= swift_limit:
            break
        if fid in selected_fids:
            continue
        ow = functions[fid]["owner"]
        if owner_counts.get(ow, 0) >= 2:
            continue
        # Skip if already directly called by a selected root of the same owner
        if any(
            functions[existing]["owner"] == ow and fid in reachable_set(existing)
            for existing in selected_fids
        ):
            continue
        selected_fids.append(fid)
        owner_counts[ow] = owner_counts.get(ow, 0) + 1

    for fid in py_candidates:
        if len(selected_fids) >= max_processes:
            break
        if fid in selected_fids:
            continue
        selected_fids.append(fid)

    # Auto-derive real AST cross-process buses (including HTTP hops!)
    selected_set = set(selected_fids)
    pid_by_fid = {fid: f"p{i}" for i, fid in enumerate(selected_fids)}
    owner_to_pids: dict[str, list[str]] = {}
    for fid in selected_fids:
        owner_to_pids.setdefault(functions[fid]["owner"], []).append(fid)

    raw_edges: dict[tuple[str, str], tuple[str, str]] = {}
    for src_fid in selected_fids:
        q: deque[tuple[str, str | None]] = deque([(src_fid, None)])
        visited: set[str] = {src_fid}
        while q:
            cur, http_seen = q.popleft()
            for c in direct_calls.get(cur, ()):
                nxt = c["id"]
                if nxt not in functions or nxt == src_fid:
                    continue
                step_http = c.get("http") or http_seen
                if nxt in selected_set:
                    edge_key = (src_fid, nxt)
                    if edge_key not in raw_edges:
                        label = step_http or functions[nxt]["name"]
                        cat = "io" if step_http else semantic_category(functions[nxt]["name"], functions[nxt]["owner"])
                        raw_edges[edge_key] = (label, cat)
                    continue
                # If calling another method on a selected process's owner (e.g., LibraryModel.saveProgress -> LibraryModel.apply)
                nxt_owner = functions[nxt]["owner"]
                if nxt_owner != functions[src_fid]["owner"] and nxt_owner in owner_to_pids and nxt not in visited:
                    target_root = owner_to_pids[nxt_owner][0]
                    edge_key = (src_fid, target_root)
                    if edge_key not in raw_edges and target_root != src_fid:
                        label = step_http or functions[nxt]["name"]
                        cat = "io" if step_http else semantic_category(functions[nxt]["name"], nxt_owner)
                        raw_edges[edge_key] = (label, cat)
                if nxt not in visited:
                    visited.add(nxt)
                    q.append((nxt, step_http))

    # Topological column assignment (0..4) purely from real directed edges!
    in_deg: dict[str, int] = {fid: 0 for fid in selected_fids}
    out_map: dict[str, list[str]] = {fid: [] for fid in selected_fids}
    for a, b in raw_edges:
        out_map[a].append(b)
        in_deg[b] += 1

    col_of: dict[str, int] = {}
    for fid in selected_fids:
        if functions[fid].get("lang") == "python":
            col_of[fid] = 3
        elif in_deg[fid] == 0 or triggers_by_fn.get(fid):
            col_of[fid] = 0
        else:
            col_of[fid] = 1

    for _ in range(4):
        for a, b in raw_edges:
            if functions[b].get("lang") == "python":
                if functions[a].get("lang") == "python":
                    col_of[b] = max(col_of[b], col_of[a] + 1)
                else:
                    col_of[b] = max(col_of[b], 3)
            elif col_of[b] <= col_of[a] and col_of[a] < 2:
                col_of[b] = min(2, col_of[a] + 1)

    # Balance columns so no non-Python column stacks >3 processes vertically
    for c_idx in (0, 1):
        in_c = [fid for fid in selected_fids if col_of[fid] == c_idx]
        if len(in_c) > 3:
            for overflow_fid in in_c[3:]:
                col_of[overflow_fid] = c_idx + 1

    # Re-pack column numbers densely (0, 1, 2, ...)
    used_cols = sorted(set(col_of.values()))
    remap = {old: idx for idx, old in enumerate(used_cols)}

    system_processes: list[dict[str, Any]] = []
    for fid in selected_fids:
        fn = functions[fid]
        cat = "io" if fn.get("lang") == "python" else semantic_category(fn["name"], fn["owner"])
        system_processes.append(
            {
                "id": pid_by_fid[fid],
                "fnId": fid,
                "title": _human_title(fn),
                "cat": cat,
                "col": remap[col_of[fid]],
                "triggers": triggers_by_fn.get(fid, []),
            }
        )

    system_buses: list[dict[str, str]] = [
        {
            "from": pid_by_fid[a],
            "to": pid_by_fid[b],
            "label": label,
            "cat": cat,
        }
        for (a, b), (label, cat) in sorted(raw_edges.items())
    ]
    return system_processes, system_buses


def _parse_repo_functions(
    root: Path,
    swift_rel_paths: list[str],
    python_rel_paths: list[tuple[str, str]],
) -> tuple[
    dict[str, dict[str, Any]],
    list[tuple[str, Path, list[str], SExpr]],
    dict[str, dict[str, str]],
    dict[str, set[str]],
]:
    swift_trees, type_roles, state_fields, field_types, global_prop_types, protocol_impls = _batch_dump_swift_trees(
        root, swift_rel_paths
    )

    known_swift: dict[str, str] = {}
    for _, _, _, sexpr_root in swift_trees:
        for owner, ch in _iter_swift_members(sexpr_root):
            short = (ch.tokens[0] if ch.tokens else ch.tag).split("(", 1)[0]
            if short in ("deinit", "hash", "encode", "debugDescription", "description", "init"):
                continue
            known_swift[f"{owner}.{short}"] = f"{owner}.{short}"

    py_trees: list[tuple[str, str, list[str], ast.Module]] = []
    known_py: dict[str, str] = {}
    http_routes: dict[tuple[str, str], str] = {}
    for mod, rel in python_rel_paths:
        path = root / rel
        if not path.exists():
            continue
        raw_lines = path.read_text(encoding="utf-8").splitlines()
        tree = ast.parse("\n".join(raw_lines), filename=str(path))
        py_trees.append((mod, rel, raw_lines, tree))
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fid = f"py:{mod}.{node.name}"
                known_py[fid] = fid
                known_py.setdefault(node.name, fid)
                for dec in node.decorator_list:
                    if (
                        isinstance(dec, ast.Call)
                        and isinstance(dec.func, ast.Attribute)
                        and dec.func.attr in ("get", "post", "put", "delete", "patch")
                        and dec.args
                        and isinstance(dec.args[0], ast.Constant)
                        and isinstance(dec.args[0].value, str)
                    ):
                        http_routes[(dec.func.attr.upper(), _norm_http_path(dec.args[0].value))] = fid

    raw_functions: dict[str, dict[str, Any]] = {}
    for rel, path, raw_lines, sexpr_root in swift_trees:
        mod = module_for_swift_path(rel)
        covered: dict[int, int] = {}
        for owner, ch in _iter_swift_members(sexpr_root):
            short = (ch.tokens[0] if ch.tokens else ch.tag).split("(", 1)[0]
            if short in ("deinit", "hash", "encode", "debugDescription", "description", "init"):
                continue
            brace = ch.child("brace_stmt")
            if brace is None:
                continue
            fid = f"{owner}.{short}"
            if fid in raw_functions:
                continue
            ptypes = _extract_param_types(raw_lines, ch.line_start, brace.line_start)
            env: dict[str, str] = {sf: "Unknown" for sf in state_fields.get(owner, ())}
            params: list[dict[str, str]] = []
            plist = ch.child("parameter_list")
            if plist:
                for p in plist.children_of("parameter"):
                    pn = p.tokens[0] if p.tokens else "?"
                    pt = ptypes.get(pn, "Unknown")
                    env[pn] = pt
                    params.append({"name": pn, "type": pt, "cat": semantic_category(pn, pt)})
            res_node = ch.child("result")
            ret_type = _format_type_node(res_node) if res_node else ("Void" if ch.tag == "func_decl" else owner)
            body = _parse_swift_block(brace, env, covered, raw_lines, known_swift, owner, fid)
            if not body:
                continue
            ls = ch.line_start
            le = ch.line_end or brace.line_end or ls
            src_map = {str(ln): raw_lines[ln - 1] for ln in range(max(1, ls), min(len(raw_lines), le) + 1)}
            fn_text = "\n".join(src_map.values())
            http_badge = None
            http_target = None
            pm = HTTP_PATH_RE.search(fn_text)
            if pm:
                mm = HTTP_METHOD_RE.search(fn_text)
                method = mm.group(1) if mm else "GET"
                norm_p = _norm_http_path(pm.group(1))
                http_badge = f"{method} {norm_p}"
                http_target = http_routes.get((method, norm_p))
            raw_functions[fid] = {
                "id": fid,
                "name": short,
                "owner": owner,
                "module": mod,
                "role": type_roles.get(owner, "Pure"),
                "file": path.name,
                "relPath": rel,
                "lang": "swift",
                "params": params,
                "returns": ret_type,
                "http": http_badge,
                "httpTarget": http_target,
                "body": body,
                "line": ls,
                "endLine": le,
                "src": src_map,
            }

    for mod, rel, raw_lines, tree in py_trees:
        covered = {}
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            fid = f"py:{mod}.{node.name}"
            params = [
                {"name": a.arg, "type": "Unknown", "cat": semantic_category(a.arg, "Unknown")}
                for a in node.args.args
                if a.arg != "self"
            ]
            body = _parse_py_block(node.body, covered, known_py, mod, fid)
            if not body:
                continue
            ls = node.lineno
            le = getattr(node, "end_lineno", ls)
            src_map = {str(ln): raw_lines[ln - 1] for ln in range(max(1, ls), min(len(raw_lines), le) + 1)}
            raw_functions[fid] = {
                "id": fid,
                "name": node.name,
                "owner": mod,
                "module": f"server/{mod}",
                "role": "Worker",
                "file": Path(rel).name,
                "relPath": rel,
                "lang": "python",
                "params": params,
                "returns": "Any",
                "http": None,
                "httpTarget": None,
                "body": body,
                "line": ls,
                "endLine": le,
                "src": src_map,
            }

    wrappers: dict[str, str] = {}
    for fid, fn in raw_functions.items():
        if fn["lang"] != "swift":
            continue
        target = _is_trivial_wrapper(fn, raw_functions, field_types, global_prop_types, protocol_impls)
        if target and fid.startswith("global.") and fid.endswith("Reduce"):
            wrappers[fid] = target

    functions: dict[str, dict[str, Any]] = {}
    for fid, fn in raw_functions.items():
        owner = fn["owner"]
        state_set = state_fields.get(owner, set())
        param_names = {p["name"] for p in fn["params"]}
        env_types = {p["name"]: p["type"] for p in fn["params"]}
        for sf in state_set:
            env_types.setdefault(sf, "Unknown")
        norm_body = [
            _normalize_stmt(
                st,
                owner,
                fid,
                fn["src"],
                raw_functions,
                wrappers,
                param_names,
                state_set,
                env_types,
                field_types,
                global_prop_types,
                protocol_impls,
            )
            for st in fn["body"]
            if st.get("kind") != "local_fn" and not _is_log_or_local_fn_stmt(_read_src_slice(fn["src"], int(st.get("line") or 0)))
        ]
        if not norm_body:
            continue
        functions[fid] = {
            "id": fid,
            "name": fn["name"],
            "owner": owner,
            "module": fn["module"],
            "role": fn["role"],
            "file": fn["file"],
            "relPath": fn["relPath"],
            "lang": fn["lang"],
            "line": fn["line"],
            "endLine": fn["endLine"],
            "params": fn["params"],
            "stateFields": sorted(state_set),
            "http": fn["http"],
            "httpTarget": fn["httpTarget"],
            "body": norm_body,
        }

    return functions, swift_trees, field_types, global_prop_types


def _mark_tree_diff(stmts: list[dict[str, Any]], status: str) -> int:
    count = 0
    for st in stmts:
        st["diff"] = status
        count += 1
        for key in ("body", "thenBody", "elseBody", "catchBody"):
            if st.get(key):
                count += _mark_tree_diff(st[key], status)
        for cs in st.get("cases") or []:
            if cs.get("body"):
                count += _mark_tree_diff(cs["body"], status)
    return count


def _annotate_head_stmts(
    stmts: list[dict[str, Any]],
    changed_lines: set[int],
) -> tuple[int, bool]:
    changed_count = 0
    any_changed = False
    for st in stmts:
        ln = int(st.get("line") or 0)
        child_changed = False
        for key in ("body", "thenBody", "elseBody", "catchBody"):
            if st.get(key):
                c_n, c_any = _annotate_head_stmts(st[key], changed_lines)
                changed_count += c_n
                child_changed = child_changed or c_any
        for cs in st.get("cases") or []:
            if cs.get("body"):
                c_n, c_any = _annotate_head_stmts(cs["body"], changed_lines)
                changed_count += c_n
                child_changed = child_changed or c_any
        if ln in changed_lines:
            st["diff"] = "changed"
            changed_count += 1
            any_changed = True
        elif child_changed:
            st["diff"] = "changed_parent"
            any_changed = True
        else:
            st["diff"] = "unchanged"
    return changed_count, any_changed


def _collect_deleted_base_stmts(
    stmts: list[dict[str, Any]],
    deleted_line_anchors: dict[int, int],
) -> list[tuple[int, dict[str, Any]]]:
    found: list[tuple[int, dict[str, Any]]] = []
    for st in stmts:
        ln = int(st.get("line") or 0)
        if ln in deleted_line_anchors:
            copy_st = json.loads(json.dumps(st))
            _mark_tree_diff([copy_st], "deleted")
            found.append((deleted_line_anchors[ln], copy_st))
            continue
        for key in ("body", "thenBody", "elseBody", "catchBody"):
            if st.get(key):
                found.extend(_collect_deleted_base_stmts(st[key], deleted_line_anchors))
        for cs in st.get("cases") or []:
            if cs.get("body"):
                found.extend(_collect_deleted_base_stmts(cs["body"], deleted_line_anchors))
    return found


def _splice_deleted_stmts(body: list[dict[str, Any]], deleted_items: list[tuple[int, dict[str, Any]]]) -> None:
    if not deleted_items:
        return
    for anchor_ln, del_st in sorted(deleted_items, key=lambda x: x[0], reverse=True):
        insert_idx = len(body)
        for idx, st in enumerate(body):
            if int(st.get("line") or 0) >= anchor_ln:
                insert_idx = idx
                break
        body.insert(insert_idx, del_st)


def _git_read_file(root: Path, rev: str, rel_path: str) -> str | None:
    res = subprocess.run(["git", "show", f"{rev}:{rel_path}"], cwd=root, capture_output=True, text=True)
    return res.stdout if res.returncode == 0 else None


def _parse_diff_spec(root: Path, diff_spec: str) -> tuple[str, str, str]:
    spec = diff_spec.strip()
    if spec.lower() in ("working", "wt", "worktree"):
        return "HEAD", "WORKING", "HEAD → Working Tree"
    if ".." in spec:
        base, head = spec.split("..", 1)
        base = base or "HEAD~1"
        head = head or "HEAD"
        return base, head, f"{base}..{head}"
    sha_res = subprocess.run(["git", "rev-parse", "--short", spec], cwd=root, capture_output=True, text=True)
    subj_res = subprocess.run(["git", "log", "-1", "--format=%s", spec], cwd=root, capture_output=True, text=True)
    short_sha = sha_res.stdout.strip() or spec
    subject = subj_res.stdout.strip()
    label = f"{short_sha} · {subject}" if subject else short_sha
    return f"{spec}~1", spec, label


def _apply_commit_diff(
    root: Path,
    diff_spec: str,
    functions: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], set[str]]:
    base_rev, head_rev, label = _parse_diff_spec(root, diff_spec)
    diff_cmd = ["git", "diff", "--name-status", base_rev]
    if head_rev != "WORKING":
        diff_cmd.append(head_rev)
    res = subprocess.run(diff_cmd, cwd=root, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"git diff failed for {diff_spec}: {res.stderr.strip()}")

    changed_files: list[tuple[str, str]] = []
    for line in res.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        status = parts[0]
        rel = parts[-1]
        if rel.endswith((".swift", ".py")) and not any(s in Path(rel).parts for s in SKIP_DIRS):
            changed_files.append((status, rel))

    file_changed_lines: dict[str, set[int]] = {}
    file_deleted_anchors: dict[str, dict[int, int]] = {}
    base_swift_files: list[str] = []
    base_py_files: list[tuple[str, str]] = []

    with TemporaryDirectory() as tmp_dir:
        tmp_root = Path(tmp_dir)
        for status, rel in changed_files:
            base_text = None if status.startswith("A") else _git_read_file(root, base_rev, rel)
            if status.startswith("D"):
                head_text = ""
            elif head_rev == "WORKING":
                p = root / rel
                head_text = p.read_text(encoding="utf-8") if p.exists() else ""
            else:
                head_text = _git_read_file(root, head_rev, rel) or ""

            base_lines = base_text.splitlines() if base_text is not None else []
            head_lines = head_text.splitlines()
            changed_set: set[int] = set()
            deleted_anchors: dict[int, int] = {}

            sm = difflib.SequenceMatcher(None, base_lines, head_lines)
            for tag, i1, i2, j1, j2 in sm.get_opcodes():
                if tag in ("insert", "replace"):
                    changed_set.update(range(j1 + 1, j2 + 1))
                elif tag == "delete":
                    for bln in range(i1 + 1, i2 + 1):
                        deleted_anchors[bln] = j1 + 1

            file_changed_lines[rel] = changed_set
            file_deleted_anchors[rel] = deleted_anchors

            if base_text is not None and (deleted_anchors or status.startswith("D")):
                dest = tmp_root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(base_text, encoding="utf-8")
                if rel.endswith(".swift"):
                    base_swift_files.append(rel)
                elif rel.endswith(".py"):
                    base_py_files.append((Path(rel).stem, rel))

        base_functions: dict[str, dict[str, Any]] = {}
        if base_swift_files or base_py_files:
            base_functions, _, _, _ = _parse_repo_functions(tmp_root, base_swift_files, base_py_files)

    changed_fids: list[str] = []
    deleted_fids: list[str] = []
    total_changed_stmts = 0
    total_deleted_stmts = 0

    for fid, fn in functions.items():
        rel = str(fn.get("relPath") or "")
        if rel not in file_changed_lines:
            _mark_tree_diff(fn["body"], "unchanged")
            fn["diffSummary"] = {"changed": 0, "deleted": 0, "status": "unchanged"}
            continue
        c_lines = file_changed_lines[rel]
        c_count, any_c = _annotate_head_stmts(fn["body"], c_lines)
        del_anchors = file_deleted_anchors.get(rel, {})
        del_items: list[tuple[int, dict[str, Any]]] = []
        if del_anchors and fid in base_functions:
            del_items = _collect_deleted_base_stmts(base_functions[fid]["body"], del_anchors)
            _splice_deleted_stmts(fn["body"], del_items)
        d_count = len(del_items)
        total_changed_stmts += c_count
        total_deleted_stmts += d_count
        if any_c or d_count > 0:
            changed_fids.append(fid)
            status_lbl = "added" if fid not in base_functions and any_c else "modified"
            fn["diffSummary"] = {"changed": c_count, "deleted": d_count, "status": status_lbl}
        else:
            fn["diffSummary"] = {"changed": 0, "deleted": 0, "status": "unchanged"}

    # Include completely deleted functions from base so removed logic is visible in red!
    for fid, bfn in base_functions.items():
        if fid in functions:
            continue
        rel = str(bfn.get("relPath") or "")
        del_anchors = file_deleted_anchors.get(rel, {})
        ls = int(bfn.get("line") or 0)
        le = int(bfn.get("endLine") or ls)
        if any(ln in del_anchors for ln in range(ls, le + 1)):
            d_n = _mark_tree_diff(bfn["body"], "deleted")
            bfn["diffSummary"] = {"changed": 0, "deleted": d_n, "status": "deleted"}
            functions[fid] = bfn
            deleted_fids.append(fid)
            total_deleted_stmts += d_n

    # Prioritize the richest touched & deleted flows onto the main canvas (not alphabetical 1-liners!)
    ranked_changed = sorted(
        changed_fids,
        key=lambda f: (
            -(functions[f]["diffSummary"]["changed"] + functions[f]["diffSummary"]["deleted"]),
            -len(functions[f]["body"]),
            f,
        ),
    )
    ranked_deleted = sorted(
        deleted_fids,
        key=lambda f: (-functions[f]["diffSummary"]["deleted"], -len(functions[f]["body"]), f),
    )
    touched_set = set(ranked_changed[:5]) | set(ranked_deleted[:3])
    diff_meta = {
        "label": label,
        "base": base_rev,
        "head": head_rev,
        "changedFiles": [rel for _, rel in changed_files],
        "changedFunctions": sorted(changed_fids),
        "deletedFunctions": sorted(deleted_fids),
        "changedCount": total_changed_stmts,
        "deletedCount": total_deleted_stmts,
    }
    return diff_meta, touched_set


def build_flow_model(
    root: Path | None = None,
    swift_paths: list[str] | None = None,
    diff_spec: str | None = None,
    max_processes: int = 10,
) -> dict[str, Any]:
    target_root = (root or REPO_ROOT).resolve()
    is_historical_head = False
    head_rev = "WORKING"
    if diff_spec and diff_spec.strip().lower() not in ("working", "wt", "worktree"):
        _, head_rev, _ = _parse_diff_spec(target_root, diff_spec)
        if head_rev != "HEAD":
            head_sha = subprocess.run(["git", "rev-parse", head_rev], cwd=target_root, capture_output=True, text=True).stdout.strip()
            cur_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=target_root, capture_output=True, text=True).stdout.strip()
            is_historical_head = bool(head_sha and cur_sha and head_sha != cur_sha)

    if is_historical_head:
        with TemporaryDirectory() as head_tmp:
            head_root = Path(head_tmp)
            arch = subprocess.run(["git", "archive", head_rev], cwd=target_root, capture_output=True)
            subprocess.run(["tar", "-x", "-C", str(head_root)], input=arch.stdout, check=True)
            s_paths = discover_repo_swift_files(head_root, swift_paths)
            p_paths = discover_repo_python_files(head_root)
            functions, swift_trees, field_types, global_prop_types = _parse_repo_functions(head_root, s_paths, p_paths)
    else:
        s_paths = discover_repo_swift_files(target_root, swift_paths)
        p_paths = discover_repo_python_files(target_root)
        functions, swift_trees, field_types, global_prop_types = _parse_repo_functions(target_root, s_paths, p_paths)

    diff_meta: dict[str, Any] | None = None
    forced_fids: set[str] | None = None
    if diff_spec:
        diff_meta, forced_fids = _apply_commit_diff(target_root, diff_spec, functions)

    triggers_by_fn = _discover_triggers(swift_trees, field_types, global_prop_types, functions)
    system_processes, system_buses = _discover_system_graph(
        functions,
        triggers_by_fn,
        max_processes=max_processes,
        forced_fids=forced_fids,
    )

    return {
        "repo": target_root.name,
        "palette": SEMANTIC_PALETTE,
        "diff": diff_meta,
        "systemProcesses": system_processes,
        "systemBuses": system_buses,
        "functions": functions,
    }


def write_flow(
    root: Path | None = None,
    out_path: Path | None = None,
    diff_spec: str | None = None,
    max_processes: int = 10,
) -> tuple[Path, dict[str, Any]]:
    from flow_ui import render_flow_html

    target_root = (root or REPO_ROOT).resolve()
    model = build_flow_model(root=target_root, diff_spec=diff_spec, max_processes=max_processes)
    dest = out_path or default_output_path(target_root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    html_text = render_flow_html(model)
    dest.write_text(html_text, encoding="utf-8")
    return dest, model


def main() -> int:
    parser = argparse.ArgumentParser(description="Generic Swift/Python living-system code flow visualizer & commit diff viewer.")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help="Path to any Swift/Python repository.")
    parser.add_argument("--out", type=Path, default=None, help="Output HTML path (defaults outside repo).")
    parser.add_argument("--diff", dest="diff_spec", default=None, help="Contrast a git commit, range (base..head), or 'working'.")
    parser.add_argument("--max-processes", type=int, default=10, help="Max top-level living processes on the main canvas.")
    parser.add_argument("--open", action="store_true", help="Open generated HTML in browser.")
    args = parser.parse_args()

    dest, model = write_flow(
        root=args.root,
        out_path=args.out,
        diff_spec=args.diff_spec,
        max_processes=args.max_processes,
    )
    diff_note = ""
    if model.get("diff"):
        d = model["diff"]
        diff_note = f" | diff={d['label']} (+{d['changedCount']} / -{d['deletedCount']})"
    print(
        f"wrote {dest} | repo={model['repo']} | processes={len(model['systemProcesses'])} "
        f"| buses={len(model['systemBuses'])} | functions={len(model['functions'])}{diff_note}"
    )
    if args.open:
        subprocess.run(["open", str(dest)], check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

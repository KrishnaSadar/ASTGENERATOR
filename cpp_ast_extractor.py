#!/usr/bin/env python3
"""
cpp_ast_extractor.py — CLEAN VERSION

Extract the Abstract Syntax Tree (AST) of a C++ source file and save it to disk.

Order of attempts (with graceful fallbacks):
  1) clang/clang++ JSON AST dump  :  -Xclang -ast-dump=json -fsyntax-only
  2) clang/clang++ TEXT AST dump  :  -Xclang -ast-dump -fsyntax-only
  3) libclang (Python) traversal  :  via clang.cindex (structured JSON)

Works on Windows, macOS, Linux. On Windows, prefer installing LLVM via winget and
optionally Visual C++ Build Tools for full header discovery. You can also pass a
full path to clang using --clang-bin and to libclang using --libclang-file/--libclang-path.

Examples
--------
# Preferred (JSON via clang):
python cpp_ast_extractor.py a.cpp -o ast.json --clang-bin "C:\\Program Files\\LLVM\\bin\\clang++.exe"

# Force TEXT AST:
python cpp_ast_extractor.py a.cpp --format text -o ast.txt --clang-bin "C:\\Program Files\\LLVM\\bin\\clang++.exe"

# Use libclang explicitly:
python cpp_ast_extractor.py a.cpp --use-libclang --libclang-file "C:\\Program Files\\LLVM\\bin\\libclang.dll" -o ast.json

# Add one or more extra compile args (repeatable):
python cpp_ast_extractor.py a.cpp -o ast.json --extra-arg -std=c++17 --extra-arg -Iinclude

"""

from __future__ import annotations
import argparse
import json
import os
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional

# ------------------------------------------------------------
# Utilities
# ------------------------------------------------------------

def which(program: str) -> Optional[str]:
    return shutil.which(program)


def run(cmd: List[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

# ------------------------------------------------------------
# clang-based dumpers
# ------------------------------------------------------------

def try_clang_json_dump(input_path: str, clang_bin: Optional[str], extra_args: List[str]) -> Optional[str]:
    candidates = [clang_bin] if clang_bin else []
    candidates += ["clang++", "clang"]
    for binname in candidates:
        if not binname:
            continue
        if not which(binname) and not os.path.isfile(binname):
            continue
        cmd = [binname, "-Xclang", "-ast-dump=json", "-fsyntax-only", *extra_args, input_path]
        proc = run(cmd)
        # JSON should appear on stdout; diagnostics on stderr. Some versions print to stderr
        text_out = proc.stdout.strip()
        text_err = proc.stderr.strip()
        if proc.returncode == 0 and text_out:
            return text_out
        if text_err.startswith("{"):
            return text_err
    return None


def try_clang_text_dump(input_path: str, clang_bin: Optional[str], extra_args: List[str]) -> Optional[str]:
    candidates = [clang_bin] if clang_bin else []
    candidates += ["clang++", "clang"]
    for binname in candidates:
        if not binname:
            continue
        if not which(binname) and not os.path.isfile(binname):
            continue
        cmd = [binname, "-Xclang", "-ast-dump", "-fsyntax-only", *extra_args, input_path]
        proc = run(cmd)
        combined = (proc.stdout or "") + (proc.stderr or "")
        if combined.strip():
            return combined
    return None

# ------------------------------------------------------------
# libclang traversal (fallback)
# ------------------------------------------------------------

def libclang_available() -> bool:
    try:
        import clang.cindex  # type: ignore
        return True
    except Exception:
        return False


def _cursor_location(cursor) -> Dict[str, Any]:
    try:
        loc = cursor.location
        return {
            "file": str(loc.file) if loc.file else None,
            "line": loc.line,
            "column": loc.column,
        }
    except Exception:
        return {"file": None, "line": None, "column": None}


def _type_spell(t) -> Optional[str]:
    try:
        return t.spelling
    except Exception:
        return None


def cursor_to_dict(cursor, max_children: int = 100000) -> Dict[str, Any]:
    node = {
        "kind": str(cursor.kind).split('.')[-1],
        "spelling": cursor.spelling,
        "displayname": getattr(cursor, 'displayname', cursor.spelling),
        "location": _cursor_location(cursor),
        "type": _type_spell(getattr(cursor, 'type', None)) if hasattr(cursor, 'type') else None,
        "children": [],
    }
    try:
        for c in cursor.get_children():
            node["children"].append(cursor_to_dict(c, max_children))
            if len(node["children"]) >= max_children:
                break
    except Exception:
        pass
    return node


def try_libclang_dump(input_path: str, libclang_file: Optional[str], libclang_path: Optional[str], extra_args: List[str]) -> Dict[str, Any]:
    try:
        from clang import cindex  # type: ignore
    except Exception as e:
        raise RuntimeError("Python package 'clang' not installed. Install it with: pip install clang") from e

    # Allow explicit configuration or env vars
    libclang_file = libclang_file or os.environ.get("LIBCLANG_FILE")
    libclang_path = libclang_path or os.environ.get("LIBCLANG_PATH")

    if libclang_file:
        cindex.Config.set_library_file(libclang_file)
    elif libclang_path:
        cindex.Config.set_library_path(libclang_path)

    index = cindex.Index.create()
    args = extra_args if extra_args else ["-std=c++17"]
    tu = index.parse(input_path, args=args)
    if not tu:
        raise RuntimeError("libclang failed to produce a translation unit")
    return cursor_to_dict(tu.cursor)

# ------------------------------------------------------------
# IO helpers
# ------------------------------------------------------------

def save_text(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def save_json(path: str, obj: Any) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)

# ------------------------------------------------------------
# Main
# ------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Extract AST from a C++ source file and save to a file.")
    p.add_argument("input", help="Path to input .cpp/.cc/.cxx file")
    p.add_argument("-o", "--output", help="Output file path (default: <input>.ast.json or .ast.txt)")
    p.add_argument("--format", choices=["json", "text"], default="json", help="Preferred output format")

    # clang control
    p.add_argument("--clang-bin", help="Full path or program name for clang++/clang")
    p.add_argument("--extra-arg", action="append", default=[], help="Extra compile arg to pass to clang/libclang (repeatable)")

    # libclang control
    p.add_argument("--use-libclang", action="store_true", help="Force using libclang Python bindings")
    p.add_argument("--libclang-file", help="Full path to libclang shared library (e.g., C:\\Program Files\\LLVM\\bin\\libclang.dll)")
    p.add_argument("--libclang-path", help="Directory containing libclang (e.g., C:\\Program Files\\LLVM\\bin)")

    return p.parse_args()


def main() -> None:
    args = parse_args()

    input_path = args.input
    if not os.path.isfile(input_path):
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        sys.exit(2)

    # Decide default output name
    default_output = input_path + (".ast.json" if args.format == "json" else ".ast.txt")
    output_path = args.output or default_output

    # 1) If user explicitly wants libclang, do it first
    if args.use_libclang:
        try:
            ast_obj = try_libclang_dump(input_path, args.libclang_file, args.libclang_path, args.extra_arg)
            save_json(output_path, ast_obj)
            print(f"Saved libclang JSON AST to {output_path}")
            return
        except Exception as e:
            print(f"libclang method failed: {e}", file=sys.stderr)
            sys.exit(4)

    # 2) Preferred: clang JSON AST
    if args.format == "json":
        clang_json = try_clang_json_dump(input_path, args.clang_bin, args.extra_arg)
        if clang_json:
            # pretty print if valid JSON; else save raw
            try:
                parsed = json.loads(clang_json)
                save_json(output_path, parsed)
                print(f"Saved clang JSON AST to {output_path}")
                return
            except Exception:
                save_text(output_path, clang_json)
                print(f"Saved raw clang AST output to {output_path}")
                return

    # 3) clang TEXT AST (fallback or if --format text)
    text_dump = try_clang_text_dump(input_path, args.clang_bin, args.extra_arg)
    if text_dump:
        save_text(output_path, text_dump)
        print(f"Saved textual clang AST dump to {output_path}")
        return

    # 4) Final attempt: libclang (if available)
    if libclang_available():
        try:
            ast_obj = try_libclang_dump(input_path, args.libclang_file, args.libclang_path, args.extra_arg)
            save_json(output_path, ast_obj)
            print(f"Saved libclang-generated JSON AST to {output_path}")
            return
        except Exception as e:
            print(f"libclang fallback failed: {e}", file=sys.stderr)

    print("Failed to extract AST: no suitable clang or libclang available, or file could not be parsed.", file=sys.stderr)
    sys.exit(5)


if __name__ == "__main__":
    main()

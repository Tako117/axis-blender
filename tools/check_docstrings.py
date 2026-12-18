"""Fail if a public class/function/method lacks a docstring or type hints.

Usage: python tools/check_docstrings.py [package_dir]
The in-Blender runner (rendering/runner.py) only needs docstrings: its bpy
objects are untyped.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

UNTYPED_OK = {"runner.py"}


def public(name: str) -> bool:
    return not name.startswith("_")


def is_setter(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(isinstance(d, ast.Attribute) and d.attr in ("setter", "deleter") for d in fn.decorator_list)


def check_func(fn: ast.FunctionDef | ast.AsyncFunctionDef, where: str, typed: bool, problems: list[str],
               is_method: bool) -> None:
    if is_setter(fn):  # documented on the property getter
        return
    if not ast.get_docstring(fn):
        problems.append(f"{where}: missing docstring")
    if not typed:
        return
    args = fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs
    if is_method and args and args[0].arg in ("self", "cls"):
        args = args[1:]
    for a in args:
        if a.annotation is None:
            problems.append(f"{where}: parameter '{a.arg}' has no type hint")
    for va in (fn.args.vararg, fn.args.kwarg):
        if va is not None and va.annotation is None:
            problems.append(f"{where}: parameter '*{va.arg}' has no type hint")
    if fn.returns is None and fn.name != "__init__":
        problems.append(f"{where}: missing return type")


def main(root: str = "axis3d") -> int:
    problems: list[str] = []
    for path in sorted(Path(root).rglob("*.py")):
        typed = path.name not in UNTYPED_OK
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if not ast.get_docstring(tree):
            problems.append(f"{path}: missing module docstring")
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and public(node.name):
                check_func(node, f"{path}:{node.lineno} {node.name}()", typed, problems, False)
            elif isinstance(node, ast.ClassDef) and public(node.name):
                if not ast.get_docstring(node):
                    problems.append(f"{path}:{node.lineno} class {node.name}: missing docstring")
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                            public(sub.name) or sub.name == "__init__"):
                        if sub.name == "__init__":
                            if typed:  # documented in the class docstring (Google style)
                                check_func(sub, f"{path}:{sub.lineno} {node.name}.__init__", typed,
                                           [], True)
                                args = sub.args.args[1:] + sub.args.kwonlyargs
                                for a in args:
                                    if a.annotation is None:
                                        problems.append(f"{path}:{sub.lineno} {node.name}.__init__: "
                                                        f"parameter '{a.arg}' has no type hint")
                            continue
                        check_func(sub, f"{path}:{sub.lineno} {node.name}.{sub.name}()", typed, problems, True)
    for p in problems:
        print(p)
    print(f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))

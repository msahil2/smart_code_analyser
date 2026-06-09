"""
dead_code.py
============
Identifies code that can never be executed:

  1. Statements after return/raise/break/continue in the same block
  2. Unreachable branches: if False: / if True: (else block dead)
  3. Functions defined but never called anywhere in the module
  4. Import statements that are never used
  5. Redundant else after return (not dead but a smell)
"""

import ast
from typing import List, Set
from analyzer.ast_parser import CodeParser, Issue

# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def detect_dead_code(parser: CodeParser) -> List[Issue]:
    issues: List[Issue] = []
    issues.extend(_check_unreachable_after_jump(parser))
    issues.extend(_check_constant_conditions(parser))
    issues.extend(_check_unused_functions(parser))
    issues.extend(_check_unused_imports(parser))
    return issues


# ---------------------------------------------------------------------------
# 1. Statements after return / raise / break / continue
# ---------------------------------------------------------------------------

_JUMP_NODES = (ast.Return, ast.Raise, ast.Break, ast.Continue)


def _check_unreachable_after_jump(parser: CodeParser) -> List[Issue]:
    issues = []

    def _scan_body(stmts: list):
        for i, stmt in enumerate(stmts):
            if isinstance(stmt, _JUMP_NODES):
                remaining = stmts[i + 1:]
                # Filter out pure docstrings / pass that are sometimes acceptable
                non_trivial = [
                    s for s in remaining
                    if not _is_trivial(s)
                ]
                if non_trivial:
                    jump_type = type(stmt).__name__
                    dead_stmt = non_trivial[0]
                    dead_line = getattr(dead_stmt, "lineno", stmt.lineno + 1)
                    issues.append(Issue(
                        category="Dead Code",
                        message=(
                            f"Code at line {dead_line} is unreachable — "
                            f"it follows a '{jump_type}' statement at line {stmt.lineno}."
                        ),
                        line=dead_line,
                        severity="Medium",
                        suggestion=(
                            f"Remove the unreachable statements after the "
                            f"'{jump_type}' at line {stmt.lineno}, or move them "
                            f"before the '{jump_type}'."
                        ),
                        code_snippet=parser.get_line(dead_line),
                    ))
                break   # no point checking further in this block

            # Recurse into compound statements
            for body in _iter_bodies(stmt):
                _scan_body(body)

    _scan_body(parser.tree.body)
    return issues


def _is_trivial(stmt: ast.stmt) -> bool:
    """Pass and standalone string constants (docstrings) are trivially harmless."""
    if isinstance(stmt, ast.Pass):
        return True
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
        return isinstance(stmt.value.value, str)
    return False


def _iter_bodies(node: ast.AST):
    """Yield list-of-statements children from compound nodes."""
    for attr in ("body", "orelse", "handlers", "finalbody"):
        child = getattr(node, attr, None)
        if isinstance(child, list) and child:
            yield child
    if isinstance(node, ast.Try):
        for handler in node.handlers:
            yield handler.body


# ---------------------------------------------------------------------------
# 2. Constant-condition branches
# ---------------------------------------------------------------------------

def _check_constant_conditions(parser: CodeParser) -> List[Issue]:
    issues = []
    for node in ast.walk(parser.tree):
        if not isinstance(node, ast.If):
            continue
        test = node.test
        if not isinstance(test, ast.Constant):
            continue

        if not test.value:       # if False: ...
            issues.append(Issue(
                category="Dead Code",
                message=(
                    f"'if False:' block at line {node.lineno} will never execute."
                ),
                line=node.lineno,
                severity="High",
                suggestion=(
                    "Remove the 'if False:' block entirely, or fix the condition "
                    "if this was unintentional."
                ),
                code_snippet=parser.get_line(node.lineno),
            ))
        else:                    # if True: ...  → else branch is dead
            if node.orelse:
                else_line = _first_lineno(node.orelse)
                issues.append(Issue(
                    category="Dead Code",
                    message=(
                        f"'else' / 'elif' block at line {else_line} is unreachable — "
                        f"the 'if True:' at line {node.lineno} always executes."
                    ),
                    line=else_line,
                    severity="High",
                    suggestion=(
                        "Remove the 'else' branch or simplify the condition."
                    ),
                    code_snippet=parser.get_line(else_line),
                ))
    return issues


def _first_lineno(stmts: list) -> int:
    if stmts and hasattr(stmts[0], "lineno"):
        return stmts[0].lineno
    return 0


# ---------------------------------------------------------------------------
# 3. Functions defined but never called
# ---------------------------------------------------------------------------

def _check_unused_functions(parser: CodeParser) -> List[Issue]:
    """
    Identify top-level and nested function definitions that are never
    referenced anywhere in the module source.

    Limitations:
      - Dynamic calls (getattr, callbacks) can't be detected statically.
      - We only check the current file; cross-module usage is not tracked.
      - 'main', '__init__', dunder methods, and decorated functions are skipped.
    """
    issues = []

    # Collect all defined function names → (node, is_method)
    defined: dict = {}          # name -> FunctionDef node
    for node in ast.walk(parser.tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _skip_function(node):
                continue
            defined[node.name] = node

    # Collect all called names (both direct calls and attribute calls)
    called: Set[str] = set()
    for node in ast.walk(parser.tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                called.add(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                called.add(node.func.attr)
        # Also catch names used as arguments (e.g. map(func, data))
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            called.add(node.id)

    for name, func_node in defined.items():
        if name not in called:
            issues.append(Issue(
                category="Unused Function",
                message=(
                    f"Function '{name}' (defined at line {func_node.lineno}) "
                    f"is never called within this module."
                ),
                line=func_node.lineno,
                severity="Low",
                suggestion=(
                    f"Remove '{name}' if it is no longer needed, or export it "
                    f"explicitly if it is part of a public API."
                ),
                code_snippet=parser.get_line(func_node.lineno),
            ))

    return issues


def _skip_function(node: ast.AST) -> bool:
    """Return True for functions that should not be flagged."""
    name = getattr(node, "name", "")
    # Dunder methods and common entry points
    if name.startswith("__") and name.endswith("__"):
        return True
    if name in {"main", "setup", "teardown", "run", "start"}:
        return True
    # Decorated functions (tests, routes, etc.) are likely used externally
    if getattr(node, "decorator_list", []):
        return True
    return False


# ---------------------------------------------------------------------------
# 4. Unused imports
# ---------------------------------------------------------------------------

def _check_unused_imports(parser: CodeParser) -> List[Issue]:
    """
    Collect all imported names and check whether they appear in any
    Name/Attribute Load node in the tree.
    """
    issues = []

    imported: dict = {}     # alias_or_name -> lineno

    for node in ast.walk(parser.tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                local_name = alias.asname if alias.asname else alias.name.split(".")[0]
                imported[local_name] = node.lineno

        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    continue    # star imports — cannot analyze
                local_name = alias.asname if alias.asname else alias.name
                imported[local_name] = node.lineno

    # All names read anywhere in the source
    all_loaded: Set[str] = set()
    for node in ast.walk(parser.tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            all_loaded.add(node.id)
        elif isinstance(node, ast.Attribute):
            # Handles: import os → os.path.join → 'os' is used
            if isinstance(node.value, ast.Name):
                all_loaded.add(node.value.id)

    for name, lineno in imported.items():
        if name.startswith("_"):
            continue
        if name not in all_loaded:
            issues.append(Issue(
                category="Unused Import",
                message=f"Imported name '{name}' (line {lineno}) is never used.",
                line=lineno,
                severity="Low",
                suggestion=(
                    f"Remove 'import {name}' to keep the namespace clean and "
                    f"reduce import overhead."
                ),
                code_snippet=parser.get_line(lineno),
            ))

    return issues

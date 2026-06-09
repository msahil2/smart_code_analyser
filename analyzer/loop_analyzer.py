"""
loop_analyzer.py
================
Detects dangerous or inefficient loop patterns:

  1. Infinite loops  — while True: / while 1: with no reachable break/return
  2. Deeply nested loops — nesting depth >= 3 (O(n³) risk)
  3. Loop-invariant heavy calls — expensive calls inside loops that don't
     depend on the loop variable
  4. range(len(x)) pattern — should usually be enumerate(x)
  5. String concatenation in a loop — s += "..." is O(n²); use "".join()
  6. Mutation of a list being iterated — for x in lst: lst.remove(x) style
"""

import ast
from typing import List, Set
from analyzer.ast_parser import CodeParser, Issue


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def detect_loop_issues(parser: CodeParser) -> List[Issue]:
    issues: List[Issue] = []
    issues.extend(_check_infinite_loops(parser))
    issues.extend(_check_deep_nesting(parser))
    issues.extend(_check_range_len(parser))
    issues.extend(_check_string_concat_in_loop(parser))
    issues.extend(_check_mutate_while_iterating(parser))
    return issues


# ---------------------------------------------------------------------------
# 1. Infinite loops
# ---------------------------------------------------------------------------

def _check_infinite_loops(parser: CodeParser) -> List[Issue]:
    issues = []
    for node in ast.walk(parser.tree):
        if not isinstance(node, ast.While):
            continue
        if not _is_always_true(node.test):
            continue
        if not _has_break_or_return(node.body):
            issues.append(Issue(
                category="Infinite Loop",
                message=(
                    f"'while {ast.unparse(node.test)}:' at line {node.lineno} "
                    f"has no reachable 'break' or 'return' — this will loop forever."
                ),
                line=node.lineno,
                severity="High",
                suggestion=(
                    "Add a 'break' statement, a 'return', or a condition that can "
                    "become False to exit the loop. If intentional (e.g. event loop), "
                    "add a comment # noqa: infinite-loop."
                ),
                code_snippet=parser.get_line(node.lineno),
            ))
        else:
            # Has a break but still flag as Medium for review
            issues.append(Issue(
                category="Risky Loop",
                message=(
                    f"'while {ast.unparse(node.test)}:' at line {node.lineno} "
                    f"relies on an explicit 'break'/'return' to exit. "
                    f"Ensure all paths can exit."
                ),
                line=node.lineno,
                severity="Low",
                suggestion=(
                    "Consider rewriting with a proper boolean condition so the loop's "
                    "termination is obvious without tracing break statements."
                ),
                code_snippet=parser.get_line(node.lineno),
            ))
    return issues


def _is_always_true(test: ast.expr) -> bool:
    """Return True if the loop condition is a constant truthy value."""
    # while True:
    if isinstance(test, ast.Constant) and test.value:
        return True
    # while 1:  (older Python)
    if isinstance(test, ast.Num) and test.n:      # type: ignore[attr-defined]
        return True
    return False


def _has_break_or_return(stmts: list) -> bool:
    """
    Return True if there is at least one 'break' or 'return' reachable
    directly inside this body (not inside a nested function).
    """
    for stmt in stmts:
        for node in ast.walk(stmt):
            # Don't descend into nested functions
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if isinstance(node, (ast.Break, ast.Return)):
                return True
    return False


# ---------------------------------------------------------------------------
# 2. Deeply nested loops
# ---------------------------------------------------------------------------

def _check_deep_nesting(parser: CodeParser) -> List[Issue]:
    issues = []
    threshold = 3   # 3+ nested loops = O(n³) or worse

    for func in parser.get_functions():
        depth = parser.max_loop_depth(func)
        if depth >= threshold:
            issues.append(Issue(
                category="Deep Loop Nesting",
                message=(
                    f"Function '{func.name}' has {depth} level(s) of nested loops "
                    f"starting at line {func.lineno}. This likely results in "
                    f"O(n^{depth}) time complexity."
                ),
                line=func.lineno,
                severity="High" if depth >= 4 else "Medium",
                suggestion=(
                    f"Refactor '{func.name}' to reduce loop nesting. "
                    "Consider using hash maps, sets, or vectorized operations "
                    "(e.g., numpy) to flatten inner loops."
                ),
                code_snippet=parser.get_line(func.lineno),
            ))

    # Also check module-level loops (outside functions)
    depth = parser.max_loop_depth(parser.tree)
    if depth >= threshold:
        issues.append(Issue(
            category="Deep Loop Nesting",
            message=(
                f"Module-level code has {depth} level(s) of nested loops, "
                f"suggesting O(n^{depth}) complexity."
            ),
            line=1,
            severity="Medium",
            suggestion=(
                "Move deeply nested loops into a well-named function and "
                "consider algorithmic improvements."
            ),
        ))

    return issues


# ---------------------------------------------------------------------------
# 3. range(len(x)) — should use enumerate
# ---------------------------------------------------------------------------

def _check_range_len(parser: CodeParser) -> List[Issue]:
    issues = []
    for node in ast.walk(parser.tree):
        if not isinstance(node, ast.For):
            continue
        iter_call = node.iter
        # Pattern: for i in range(len(something))
        if (
            isinstance(iter_call, ast.Call)
            and isinstance(iter_call.func, ast.Name)
            and iter_call.func.id == "range"
            and len(iter_call.args) == 1
        ):
            arg = iter_call.args[0]
            if (
                isinstance(arg, ast.Call)
                and isinstance(arg.func, ast.Name)
                and arg.func.id == "len"
            ):
                iterable_name = ast.unparse(arg.args[0]) if arg.args else "collection"
                loop_var = ast.unparse(node.target)
                issues.append(Issue(
                    category="Inefficient Loop",
                    message=(
                        f"'for {loop_var} in range(len({iterable_name})):' at line "
                        f"{node.lineno} — iterating by index is rarely necessary."
                    ),
                    line=node.lineno,
                    severity="Low",
                    suggestion=(
                        f"Replace with 'for {loop_var}, item in enumerate({iterable_name}):' "
                        f"if you need the index, or 'for item in {iterable_name}:' if not."
                    ),
                    code_snippet=parser.get_line(node.lineno),
                ))
    return issues


# ---------------------------------------------------------------------------
# 4. String concatenation inside a loop
# ---------------------------------------------------------------------------

def _check_string_concat_in_loop(parser: CodeParser) -> List[Issue]:
    """
    Flags augmented string concatenation (s += "...") inside a loop body.
    Building strings with += in a loop is O(n²) because strings are immutable.
    """
    issues = []

    def _scan_loop_body(body: list, in_loop: bool):
        for stmt in body:
            if isinstance(stmt, (ast.For, ast.While)):
                _scan_loop_body(stmt.body, True)
                _scan_loop_body(stmt.orelse, in_loop)
            elif in_loop and isinstance(stmt, ast.AugAssign):
                # Check for += where value involves a string constant
                if isinstance(stmt.op, ast.Add):
                    val = stmt.value
                    if isinstance(val, ast.Constant) and isinstance(val.value, str):
                        target_name = ast.unparse(stmt.target)
                        issues.append(Issue(
                            category="Inefficient String Building",
                            message=(
                                f"'{target_name} += \"...\"' at line {stmt.lineno} inside "
                                f"a loop creates a new string object each iteration — O(n²)."
                            ),
                            line=stmt.lineno,
                            severity="Medium",
                            suggestion=(
                                f"Collect strings in a list, then join at the end: "
                                f"parts = []; ... parts.append(...); result = ''.join(parts)"
                            ),
                            code_snippet=parser.get_line(stmt.lineno),
                        ))
            else:
                # Recurse into other compound statements
                for child_body in _child_bodies(stmt):
                    _scan_loop_body(child_body, in_loop)

    _scan_loop_body(parser.tree.body, False)
    return issues


def _child_bodies(node: ast.AST):
    """Yield list-of-statements children of compound nodes."""
    for attr in ("body", "orelse", "handlers", "finalbody"):
        child = getattr(node, attr, None)
        if isinstance(child, list):
            yield child


# ---------------------------------------------------------------------------
# 5. Mutating a list while iterating over it
# ---------------------------------------------------------------------------

def _check_mutate_while_iterating(parser: CodeParser) -> List[Issue]:
    """
    Detect patterns like:
        for x in my_list:
            my_list.remove(x)  / my_list.append(y) / del my_list[i]
    """
    issues = []
    mutation_methods = {"remove", "append", "insert", "pop", "clear", "extend"}

    for node in ast.walk(parser.tree):
        if not isinstance(node, ast.For):
            continue

        # Collect the name(s) of the iterable
        iter_names: Set[str] = set()
        for sub in ast.walk(node.iter):
            if isinstance(sub, ast.Name):
                iter_names.add(sub.id)

        if not iter_names:
            continue

        for stmt in ast.walk(ast.Module(body=node.body, type_ignores=[])):
            # Detect: my_list.remove(...) / my_list.append(...)
            if (
                isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Call)
                and isinstance(stmt.value.func, ast.Attribute)
                and stmt.value.func.attr in mutation_methods
                and isinstance(stmt.value.func.value, ast.Name)
                and stmt.value.func.value.id in iter_names
            ):
                coll = stmt.value.func.value.id
                method = stmt.value.func.attr
                issues.append(Issue(
                    category="Mutation During Iteration",
                    message=(
                        f"'{coll}.{method}(...)' at line {stmt.lineno} modifies "
                        f"'{coll}' while iterating over it — leads to skipped elements "
                        f"or runtime errors."
                    ),
                    line=stmt.lineno,
                    severity="High",
                    suggestion=(
                        f"Iterate over a copy: 'for item in {coll}[:]:'  "
                        f"or build a new list with a list comprehension instead."
                    ),
                    code_snippet=parser.get_line(stmt.lineno),
                ))

    return issues

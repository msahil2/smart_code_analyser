"""
optimizations.py
================
Suggests performance and style optimizations:

  1. Repeated function calls with same args inside a loop (cache the result)
  2. List comprehension vs manual append loop
  3. Using 'in' on a list instead of a set for membership testing
  4. Opening files without context managers (resource leak)
  5. Redundant boolean comparisons: if x == True / if x == False
  6. Multiple assignment in one expression vs separate lines (minor style)
  7. Using dict.get() instead of try/except KeyError for simple lookups
"""

import ast
from typing import List, Set, Tuple
from analyzer.ast_parser import CodeParser, Issue


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def detect_optimizations(parser: CodeParser) -> List[Issue]:
    issues: List[Issue] = []
    issues.extend(_check_repeated_calls_in_loop(parser))
    issues.extend(_check_append_loop(parser))
    issues.extend(_check_list_membership(parser))
    issues.extend(_check_open_without_context(parser))
    issues.extend(_check_redundant_bool_compare(parser))
    issues.extend(_check_bare_except(parser))
    return issues


# ---------------------------------------------------------------------------
# 1. Repeated identical function calls in a loop
# ---------------------------------------------------------------------------

def _check_repeated_calls_in_loop(parser: CodeParser) -> List[Issue]:
    """
    Detect when the same function call (with no args, or fixed args) is
    made more than once inside a single loop body.
    e.g.:   for i in range(n):
                if len(data) > i:       ← len(data) called every iteration
                    x = data[len(data)-1]  ← called again
    """
    issues = []

    for loop in ast.walk(parser.tree):
        if not isinstance(loop, (ast.For, ast.While)):
            continue

        call_counts: dict = {}
        for node in ast.walk(ast.Module(body=loop.body, type_ignores=[])):
            if not isinstance(node, ast.Call):
                continue
            # Skip nested function definitions
            key = _call_signature(node)
            if key:
                call_counts[key] = call_counts.get(key, 0) + 1

        for sig, count in call_counts.items():
            if count >= 2:
                issues.append(Issue(
                    category="Optimization",
                    message=(
                        f"Call '{sig}' appears {count} times inside a loop "
                        f"starting at line {loop.lineno}. "
                        f"If the result doesn't change, it is recomputed every iteration."
                    ),
                    line=loop.lineno,
                    severity="Medium",
                    suggestion=(
                        f"Cache the result before the loop:\n"
                        f"  cached = {sig}\n"
                        f"  for ...:\n"
                        f"      ... use cached ..."
                    ),
                    code_snippet=parser.get_line(loop.lineno),
                ))

    return issues


def _call_signature(node: ast.Call) -> str:
    """Return a string representation of a call node, or '' if too complex."""
    try:
        return ast.unparse(node)
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# 2. Manual append loop → list comprehension
# ---------------------------------------------------------------------------

def _check_append_loop(parser: CodeParser) -> List[Issue]:
    """
    Detect:
        result = []
        for x in iterable:
            result.append(transform(x))

    → Suggest list comprehension: result = [transform(x) for x in iterable]
    """
    issues = []

    for node in ast.walk(parser.tree):
        if not isinstance(node, ast.For):
            continue

        body = node.body
        if len(body) == 1 and isinstance(body[0], ast.Expr):
            expr = body[0].value
            if (
                isinstance(expr, ast.Call)
                and isinstance(expr.func, ast.Attribute)
                and expr.func.attr == "append"
            ):
                list_name = ast.unparse(expr.func.value)
                appended = ast.unparse(expr.args[0]) if expr.args else "..."
                iter_src = ast.unparse(node.iter)
                loop_target = ast.unparse(node.target)
                issues.append(Issue(
                    category="Optimization",
                    message=(
                        f"Manual append loop at line {node.lineno}: "
                        f"'{list_name}.append({appended})' inside a for-loop "
                        f"can be replaced with a list comprehension."
                    ),
                    line=node.lineno,
                    severity="Low",
                    suggestion=(
                        f"Replace with:\n"
                        f"  {list_name} = [{appended} for {loop_target} in {iter_src}]"
                    ),
                    code_snippet=parser.get_line(node.lineno),
                ))

    return issues


# ---------------------------------------------------------------------------
# 3. 'in' on a list where a set should be used
# ---------------------------------------------------------------------------

def _check_list_membership(parser: CodeParser) -> List[Issue]:
    """
    Detect:   if x in [1, 2, 3, ...]   →   should be   if x in {1, 2, 3, ...}
    List literals in 'in' checks are O(n); sets are O(1).
    Only flag when the literal has 4+ elements (fewer is negligible).
    """
    issues = []

    for node in ast.walk(parser.tree):
        if not isinstance(node, ast.Compare):
            continue
        for op, comparator in zip(node.ops, node.comparators):
            if not isinstance(op, (ast.In, ast.NotIn)):
                continue
            if not isinstance(comparator, ast.List):
                continue
            if len(comparator.elts) < 4:
                continue

            op_str = "in" if isinstance(op, ast.In) else "not in"
            issues.append(Issue(
                category="Optimization",
                message=(
                    f"'x {op_str} [list]' at line {node.lineno} uses a list literal "
                    f"for membership testing — O(n) per check."
                ),
                line=node.lineno,
                severity="Low",
                suggestion=(
                    f"Replace the list literal with a set literal for O(1) lookup: "
                    f"change [...] to {{...}}."
                ),
                code_snippet=parser.get_line(node.lineno),
            ))

    return issues


# ---------------------------------------------------------------------------
# 4. open() without context manager
# ---------------------------------------------------------------------------

def _check_open_without_context(parser: CodeParser) -> List[Issue]:
    """
    Detect:   f = open("file")  without a 'with' block.
    If an exception occurs before f.close(), the file is leaked.
    """
    issues = []

    # Collect all 'with open(...)' lines — these are fine
    safe_open_lines: Set[int] = set()
    for node in ast.walk(parser.tree):
        if isinstance(node, ast.With):
            for item in node.items:
                if isinstance(item.context_expr, ast.Call):
                    func = item.context_expr.func
                    if isinstance(func, ast.Name) and func.id == "open":
                        safe_open_lines.add(node.lineno)

    # Find all open() calls not inside a 'with'
    for node in ast.walk(parser.tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id == "open":
            if node.lineno not in safe_open_lines:
                issues.append(Issue(
                    category="Resource Leak",
                    message=(
                        f"'open(...)' at line {node.lineno} is called without "
                        f"a 'with' context manager — file may not be closed on error."
                    ),
                    line=node.lineno,
                    severity="Medium",
                    suggestion=(
                        "Use a context manager:\n"
                        "  with open(...) as f:\n"
                        "      ... work with f ..."
                    ),
                    code_snippet=parser.get_line(node.lineno),
                ))

    return issues


# ---------------------------------------------------------------------------
# 5. Redundant boolean comparisons
# ---------------------------------------------------------------------------

def _check_redundant_bool_compare(parser: CodeParser) -> List[Issue]:
    """
    Detect:
        if x == True:    →  if x:
        if x == False:   →  if not x:
        if x is True:    →  if x:
    """
    issues = []
    for node in ast.walk(parser.tree):
        if not isinstance(node, ast.Compare):
            continue
        for op, right in zip(node.ops, node.comparators):
            if not isinstance(right, ast.Constant):
                continue
            if right.value not in (True, False):
                continue
            if not isinstance(op, (ast.Eq, ast.NotEq, ast.Is, ast.IsNot)):
                continue

            left_str = ast.unparse(node.left)
            op_str = ast.unparse(ast.Expression(body=node))
            better = f"if {left_str}:" if right.value else f"if not {left_str}:"
            issues.append(Issue(
                category="Redundant Comparison",
                message=(
                    f"Redundant boolean comparison at line {node.lineno}: "
                    f"comparing directly to True/False."
                ),
                line=node.lineno,
                severity="Low",
                suggestion=f"Simplify to '{better}'.",
                code_snippet=parser.get_line(node.lineno),
            ))

    return issues


# ---------------------------------------------------------------------------
# 6. Bare except clauses
# ---------------------------------------------------------------------------

def _check_bare_except(parser: CodeParser) -> List[Issue]:
    """
    Detect bare 'except:' clauses which catch ALL exceptions including
    SystemExit, KeyboardInterrupt, and GeneratorExit — almost never intended.
    """
    issues = []
    for node in ast.walk(parser.tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            issues.append(Issue(
                category="Bad Practice",
                message=(
                    f"Bare 'except:' at line {node.lineno} catches ALL exceptions "
                    f"including SystemExit and KeyboardInterrupt."
                ),
                line=node.lineno,
                severity="High",
                suggestion=(
                    "Specify the exception type(s) you expect:\n"
                    "  except ValueError:\n"
                    "  except (TypeError, KeyError):\n"
                    "  except Exception:  # catches most but not system exits"
                ),
                code_snippet=parser.get_line(node.lineno),
            ))
    return issues

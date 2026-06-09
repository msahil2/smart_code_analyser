"""
code_smells.py
==============
Detects code-quality smells:

  1. Long functions  (too many lines)
  2. Too many parameters in a function
  3. Too many local variables in a function
  4. God functions / classes (do too much)
  5. Magic numbers (unexplained numeric literals)
  6. Deeply nested conditionals
  7. Duplicate code blocks (identical consecutive statements)
  8. Missing docstrings on public functions/classes
"""

import ast
from typing import List, Set
from analyzer.ast_parser import CodeParser, Issue


# ---------------------------------------------------------------------------
# Thresholds (easily tunable)
# ---------------------------------------------------------------------------

MAX_FUNCTION_LINES   = 50     # lines
MAX_PARAMS           = 5      # parameters
MAX_LOCAL_VARS       = 15     # distinct local names
MAX_IF_NESTING       = 4      # levels of if-inside-if
MAGIC_NUMBER_IGNORE  = {0, 1, -1, 2, 100, 1000}  # common / self-explanatory


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def detect_code_smells(parser: CodeParser) -> List[Issue]:
    issues: List[Issue] = []
    issues.extend(_check_long_functions(parser))
    issues.extend(_check_too_many_params(parser))
    issues.extend(_check_too_many_locals(parser))
    issues.extend(_check_magic_numbers(parser))
    issues.extend(_check_deep_if_nesting(parser))
    issues.extend(_check_missing_docstrings(parser))
    issues.extend(_check_duplicate_statements(parser))
    return issues


# ---------------------------------------------------------------------------
# 1. Long functions
# ---------------------------------------------------------------------------

def _check_long_functions(parser: CodeParser) -> List[Issue]:
    issues = []
    for func in parser.get_functions():
        line_count = parser.function_line_count(func)
        if line_count > MAX_FUNCTION_LINES:
            issues.append(Issue(
                category="Long Function",
                message=(
                    f"Function '{func.name}' (line {func.lineno}) is {line_count} lines long "
                    f"— exceeds the recommended {MAX_FUNCTION_LINES} lines."
                ),
                line=func.lineno,
                severity="Medium" if line_count < MAX_FUNCTION_LINES * 2 else "High",
                suggestion=(
                    f"Break '{func.name}' into smaller, focused helper functions. "
                    "Aim for each function to do exactly ONE thing."
                ),
                code_snippet=parser.get_line(func.lineno),
            ))
    return issues


# ---------------------------------------------------------------------------
# 2. Too many parameters
# ---------------------------------------------------------------------------

def _check_too_many_params(parser: CodeParser) -> List[Issue]:
    issues = []
    for func in parser.get_functions():
        args = func.args
        all_params = (
            args.args
            + args.posonlyargs
            + args.kwonlyargs
            + ([args.vararg] if args.vararg else [])
            + ([args.kwarg] if args.kwarg else [])
        )
        # Exclude 'self' / 'cls'
        params = [a for a in all_params if a.arg not in ("self", "cls")]
        count = len(params)
        if count > MAX_PARAMS:
            issues.append(Issue(
                category="Too Many Parameters",
                message=(
                    f"Function '{func.name}' (line {func.lineno}) has {count} parameters "
                    f"— exceeds the recommended {MAX_PARAMS}."
                ),
                line=func.lineno,
                severity="Medium",
                suggestion=(
                    f"Consider grouping related parameters into a dataclass or dict, "
                    f"or splitting '{func.name}' into smaller functions."
                ),
                code_snippet=parser.get_line(func.lineno),
            ))
    return issues


# ---------------------------------------------------------------------------
# 3. Too many local variables
# ---------------------------------------------------------------------------

def _check_too_many_locals(parser: CodeParser) -> List[Issue]:
    issues = []
    for func in parser.get_functions():
        stored, _ = _collect_local_names(func)
        # Exclude params and 'self'/'cls'
        param_names = {
            a.arg for a in (
                func.args.args + func.args.posonlyargs
                + func.args.kwonlyargs
                + ([func.args.vararg] if func.args.vararg else [])
                + ([func.args.kwarg] if func.args.kwarg else [])
            )
        }
        locals_only = {
            n for n in stored
            if n not in param_names and n not in ("self", "cls") and not n.startswith("_")
        }
        if len(locals_only) > MAX_LOCAL_VARS:
            issues.append(Issue(
                category="Too Many Variables",
                message=(
                    f"Function '{func.name}' (line {func.lineno}) defines "
                    f"{len(locals_only)} local variables — exceeds the recommended {MAX_LOCAL_VARS}."
                ),
                line=func.lineno,
                severity="Low",
                suggestion=(
                    "Too many local variables often indicate that a function is doing "
                    "too much. Extract sub-tasks into helper functions."
                ),
                code_snippet=parser.get_line(func.lineno),
            ))
    return issues


def _collect_local_names(func_node: ast.AST):
    stored, loaded = set(), set()
    for node in ast.walk(func_node):
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Store):
                stored.add(node.id)
            elif isinstance(node.ctx, ast.Load):
                loaded.add(node.id)
    return stored, loaded


# ---------------------------------------------------------------------------
# 4. Magic numbers
# ---------------------------------------------------------------------------

def _check_magic_numbers(parser: CodeParser) -> List[Issue]:
    """
    Flag numeric literals that appear outside of assignment to a named constant.
    Only flags literals inside function bodies (module-level assignment is fine).
    """
    issues = []
    seen_lines: Set[int] = set()      # avoid duplicate reports per line

    for func in parser.get_functions():
        for node in ast.walk(func):
            if not isinstance(node, ast.Constant):
                continue
            if not isinstance(node.value, (int, float)):
                continue
            if node.value in MAGIC_NUMBER_IGNORE:
                continue
            lineno = getattr(node, "lineno", 0)
            if lineno in seen_lines:
                continue

            # Check if it's the right-hand side of a simple assignment to an ALL_CAPS name
            # (i.e. it IS a named constant) — don't flag those
            parent_line = parser.get_line(lineno)
            if _looks_like_constant_assignment(parent_line):
                continue

            seen_lines.add(lineno)
            issues.append(Issue(
                category="Magic Number",
                message=(
                    f"Magic number '{node.value}' at line {lineno} inside "
                    f"'{func.name}' has no explanation."
                ),
                line=lineno,
                severity="Low",
                suggestion=(
                    f"Replace '{node.value}' with a named constant at the top of "
                    f"the module or class:\n  MAX_RETRIES = {node.value}"
                ),
                code_snippet=parent_line,
            ))

    return issues


def _looks_like_constant_assignment(line: str) -> bool:
    """Heuristic: 'MAX_SIZE = 256' — ALL_CAPS name on the left."""
    stripped = line.strip()
    parts = stripped.split("=", 1)
    if len(parts) == 2:
        lhs = parts[0].strip()
        return lhs.isupper() or lhs.replace("_", "").isupper()
    return False


# ---------------------------------------------------------------------------
# 5. Deeply nested conditionals
# ---------------------------------------------------------------------------

def _check_deep_if_nesting(parser: CodeParser) -> List[Issue]:
    issues = []
    for func in parser.get_functions():
        depth = _max_if_depth(func, 0)
        if depth >= MAX_IF_NESTING:
            issues.append(Issue(
                category="Deep Nesting",
                message=(
                    f"Function '{func.name}' (line {func.lineno}) has "
                    f"{depth} levels of nested if-statements — hard to read and test."
                ),
                line=func.lineno,
                severity="Medium",
                suggestion=(
                    "Flatten nesting using:\n"
                    "  • Early returns / guard clauses\n"
                    "  • Extracting inner blocks into helper functions\n"
                    "  • Combining conditions with 'and'/'or'"
                ),
                code_snippet=parser.get_line(func.lineno),
            ))
    return issues


def _max_if_depth(node: ast.AST, current: int) -> int:
    is_if = isinstance(node, ast.If)
    depth = current + (1 if is_if else 0)
    children = list(ast.iter_child_nodes(node))
    if not children:
        return depth
    return max((_max_if_depth(c, depth) for c in children), default=depth)


# ---------------------------------------------------------------------------
# 6. Missing docstrings
# ---------------------------------------------------------------------------

def _check_missing_docstrings(parser: CodeParser) -> List[Issue]:
    issues = []

    # Module docstring
    if not (
        parser.tree.body
        and isinstance(parser.tree.body[0], ast.Expr)
        and isinstance(parser.tree.body[0].value, ast.Constant)
        and isinstance(parser.tree.body[0].value.value, str)
    ):
        issues.append(Issue(
            category="Missing Docstring",
            message="Module has no docstring.",
            line=1,
            severity="Low",
            suggestion=(
                'Add a module-level docstring at the top:\n'
                '  """Brief description of what this module does."""'
            ),
        ))

    # Functions and classes
    for node in parser.get_functions() + parser.get_classes():
        name = getattr(node, "name", "<anonymous>")
        if name.startswith("_"):      # private — optional
            continue
        if not ast.get_docstring(node):
            issues.append(Issue(
                category="Missing Docstring",
                message=(
                    f"Public {'class' if isinstance(node, ast.ClassDef) else 'function'} "
                    f"'{name}' (line {node.lineno}) has no docstring."
                ),
                line=node.lineno,
                severity="Low",
                suggestion=(
                    f'Add a docstring as the first statement in {name}:\n'
                    f'  """{name}: Brief description."""'
                ),
                code_snippet=parser.get_line(node.lineno),
            ))

    return issues


# ---------------------------------------------------------------------------
# 7. Duplicate consecutive statements
# ---------------------------------------------------------------------------

def _check_duplicate_statements(parser: CodeParser) -> List[Issue]:
    """
    Flag consecutive, identical statements in the same block —
    typically a copy-paste error.
    """
    issues = []

    def _scan(stmts: list):
        for i in range(len(stmts) - 1):
            a, b = stmts[i], stmts[i + 1]
            try:
                if ast.unparse(a) == ast.unparse(b):
                    issues.append(Issue(
                        category="Duplicate Statement",
                        message=(
                            f"Duplicate statement at lines {a.lineno}-{b.lineno}: "
                            f"the same statement appears twice in a row."
                        ),
                        line=a.lineno,
                        severity="Medium",
                        suggestion=(
                            "Remove the duplicate. If both are intentional, "
                            "add a comment explaining why."
                        ),
                        code_snippet=parser.get_line(a.lineno),
                    ))
            except Exception:
                pass

        # Recurse
        for stmt in stmts:
            for attr in ("body", "orelse", "handlers"):
                child = getattr(stmt, attr, None)
                if isinstance(child, list):
                    _scan(child)

    _scan(parser.tree.body)
    return issues

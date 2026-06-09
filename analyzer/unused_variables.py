"""
unused_variables.py
===================
Detects variables that are assigned but never read (used) within their scope.

Strategy
--------
For every function scope (and the module-level scope):
  1. Walk the AST to collect all *stored* names (assignments, for-loop targets,
     function parameters, comprehension variables).
  2. Walk the AST to collect all *loaded* names (reads / references).
  3. Report any stored name that is never loaded.

Special cases handled:
  - Names starting with '_' are intentionally ignored (convention).
  - 'self' and 'cls' are excluded from parameter checks.
  - Augmented assignments (x += 1) count as both a store AND a load.
  - Exception alias variables (except E as e) are flagged if unused.
  - Built-in names are excluded from module-level checks.
"""

import ast
from typing import List
from analyzer.ast_parser import CodeParser, Issue

# Names that should never be flagged (builtins, dunder names, etc.)
_ALWAYS_IGNORE = frozenset({
    "self", "cls", "__name__", "__file__", "__doc__", "__package__",
    "__spec__", "__loader__", "__builtins__", "__all__", "__version__",
    "True", "False", "None",
})


def _collect_scope_names(scope_node: ast.AST):
    """
    Returns (stored, loaded) where:
      stored : dict  {name -> [lineno, ...]}   — every assignment site
      loaded : set   {name}                    — every read site
    """
    stored: dict = {}
    loaded: set = set()

    for node in ast.walk(scope_node):
        # --- stores ---
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Store):
                stored.setdefault(node.id, []).append(node.lineno)
            elif isinstance(node.ctx, ast.Load):
                loaded.add(node.id)

        # --- augmented assignments: x += 1  → also a Load ---
        elif isinstance(node, ast.AugAssign):
            if isinstance(node.target, ast.Name):
                loaded.add(node.target.id)   # reading old value
                stored.setdefault(node.target.id, []).append(node.lineno)

        # --- function / lambda parameters ---
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node is not scope_node:          # nested function, skip its body
                continue
            for arg in (
                node.args.args
                + node.args.posonlyargs
                + node.args.kwonlyargs
                + ([node.args.vararg] if node.args.vararg else [])
                + ([node.args.kwarg] if node.args.kwarg else [])
            ):
                stored.setdefault(arg.arg, []).append(arg.lineno)

        # --- for-loop target: for x in ... ---
        elif isinstance(node, ast.For):
            for sub in ast.walk(node.target):
                if isinstance(sub, ast.Name):
                    stored.setdefault(sub.id, []).append(sub.lineno)

        # --- comprehension variables ---
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            gens = node.generators if hasattr(node, "generators") else []
            for gen in gens:
                for sub in ast.walk(gen.target):
                    if isinstance(sub, ast.Name):
                        loaded.add(sub.id)      # comprehension vars are "self-used"

        # --- exception alias: except ValueError as e ---
        elif isinstance(node, ast.ExceptHandler):
            if node.name:
                stored.setdefault(node.name, []).append(node.lineno)

    return stored, loaded


def detect_unused_variables(parser: CodeParser) -> List[Issue]:
    """
    Entry point called by the main orchestrator.
    Returns a list of Issue objects for every unused variable found.
    """
    issues: List[Issue] = []

    # ---- 1. Check each function scope independently ----
    for func in parser.get_functions():
        stored, loaded = _collect_scope_names(func)
        for name, linenos in stored.items():
            if _should_skip(name):
                continue
            if name not in loaded:
                first_line = linenos[0]
                issues.append(Issue(
                    category="Unused Variable",
                    message=(
                        f"Variable '{name}' is assigned but never used "
                        f"inside function '{func.name}'."
                    ),
                    line=first_line,
                    severity=_severity(name, func),
                    suggestion=(
                        f"Remove the assignment to '{name}', or prefix it with "
                        f"'_' (e.g. '_{name}') to signal intentional non-use."
                    ),
                    code_snippet=parser.get_line(first_line),
                ))

    # ---- 2. Check module-level scope ----
    module_stored, module_loaded = _collect_module_level(parser.tree)
    for name, linenos in module_stored.items():
        if _should_skip(name):
            continue
        if name not in module_loaded:
            first_line = linenos[0]
            issues.append(Issue(
                category="Unused Variable",
                message=(
                    f"Module-level variable '{name}' is assigned but never referenced."
                ),
                line=first_line,
                severity="Low",
                suggestion=(
                    f"Delete the assignment to '{name}' if it is not needed, "
                    f"or move it inside a function."
                ),
                code_snippet=parser.get_line(first_line),
            ))

    return issues


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _collect_module_level(tree: ast.Module):
    """
    Only inspect top-level statements, excluding function/class bodies so we
    don't double-count names that are local to nested scopes.
    """
    stored: dict = {}
    loaded: set = set()

    for node in tree.body:
        # Skip function / class definitions (they have their own scopes)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            # But DO record the function / class name itself as 'stored'
            stored.setdefault(node.name, []).append(node.lineno)
            continue

        for sub in ast.walk(node):
            if isinstance(sub, ast.Name):
                if isinstance(sub.ctx, ast.Store):
                    stored.setdefault(sub.id, []).append(sub.lineno)
                elif isinstance(sub.ctx, ast.Load):
                    loaded.add(sub.id)

    return stored, loaded


def _should_skip(name: str) -> bool:
    """Return True if this name should be silently ignored."""
    if name in _ALWAYS_IGNORE:
        return True
    if name.startswith("_"):      # convention: intentionally unused
        return True
    if name.startswith("__") and name.endswith("__"):  # dunder
        return True
    return False


def _severity(name: str, func: ast.AST) -> str:
    """Assign severity based on context."""
    # Parameters that are never used are more serious than local vars
    param_names = {
        a.arg for a in (
            getattr(func, "args", None) and
            func.args.args + func.args.posonlyargs + func.args.kwonlyargs
            or []
        )
    }
    if name in param_names:
        return "Medium"
    return "Low"

"""
complexity.py
=============
Estimates Big-O time complexity for each function using AST heuristics.

Algorithm
---------
We assign a complexity class based on structural patterns:

  Pattern                           Complexity
  -------                           ----------
  No loops, no recursion            O(1)
  Single loop over n                O(n)
  Loop + sort/sorted inside         O(n log n)
  Two nested loops                  O(n²)
  Three nested loops                O(n³)
  Recursive call with halving arg   O(log n)  [heuristic]
  Recursive call + loop             O(n log n) heuristic
  Recursive call (linear)           O(n)
  Recursive call + nested loop      O(n²)

Limitations
-----------
  - Static analysis cannot determine n (input size) precisely.
  - Sorting inside a loop is detected heuristically.
  - Recursion analysis is very rough.
"""

import ast
from typing import Dict, List, Tuple
from analyzer.ast_parser import CodeParser, Issue

# ---------------------------------------------------------------------------
# Complexity labels (ordered from best to worst)
# ---------------------------------------------------------------------------

COMPLEXITY_ORDER = ["O(1)", "O(log n)", "O(n)", "O(n log n)", "O(n²)", "O(n³)", "O(n^k)"]

SORT_CALLS = {"sort", "sorted", "heapq.nlargest", "heapq.nsmallest", "heapq.heappush"}


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def estimate_complexity(parser: CodeParser) -> Tuple[Dict[str, str], List[Issue]]:
    """
    Returns:
        complexity_map : {func_name -> complexity_string}
        issues         : list of Issue objects for high-complexity functions
    """
    complexity_map: Dict[str, str] = {}
    issues: List[Issue] = []

    for func in parser.get_functions():
        complexity = _estimate_function(func, parser)
        complexity_map[func.name] = complexity

        # Flag O(n²) or worse
        if _complexity_rank(complexity) >= _complexity_rank("O(n²)"):
            issues.append(Issue(
                category="High Complexity",
                message=(
                    f"Function '{func.name}' (line {func.lineno}) has estimated "
                    f"time complexity {complexity}."
                ),
                line=func.lineno,
                severity=_severity_for(complexity),
                suggestion=_suggestion_for(func.name, complexity),
                code_snippet=parser.get_line(func.lineno),
            ))

    return complexity_map, issues


# ---------------------------------------------------------------------------
# Per-function estimation
# ---------------------------------------------------------------------------

def _estimate_function(
    func: ast.AST,
    parser: CodeParser,
) -> str:
    loop_depth  = parser.max_loop_depth(func)
    is_recursive = _is_recursive(func)
    has_sort    = _has_sort_call(func)
    halves      = _recursive_halves_input(func)

    # --- Recursive patterns ---
    if is_recursive:
        if halves and loop_depth == 0:
            return "O(log n)"
        if halves and loop_depth == 1:
            return "O(n log n)"   # e.g. merge sort
        if loop_depth >= 2:
            return "O(n²)"
        if loop_depth == 1:
            return "O(n log n)"
        return "O(n)"             # linear recursion

    # --- Iterative patterns ---
    if loop_depth == 0:
        return "O(1)"
    if loop_depth == 1:
        if has_sort:
            return "O(n log n)"
        return "O(n)"
    if loop_depth == 2:
        if has_sort:
            return "O(n² log n)"
        return "O(n²)"
    if loop_depth == 3:
        return "O(n³)"
    return "O(n^k)"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_recursive(func: ast.AST) -> bool:
    """Return True if the function calls itself anywhere in its body."""
    func_name = getattr(func, "name", None)
    if not func_name:
        return False
    for node in ast.walk(func):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == func_name:
                return True
            if (
                isinstance(node.func, ast.Attribute)
                and node.func.attr == func_name
            ):
                return True
    return False


def _recursive_halves_input(func: ast.AST) -> bool:
    """
    Heuristic: detect divide-and-conquer by looking for
    //2, /2, len(x)//2, mid patterns in the recursive call argument.
    """
    func_name = getattr(func, "name", None)
    if not func_name:
        return False
    for node in ast.walk(func):
        if not isinstance(node, ast.Call):
            continue
        fname = ""
        if isinstance(node.func, ast.Name):
            fname = node.func.id
        elif isinstance(node.func, ast.Attribute):
            fname = node.func.attr
        if fname != func_name:
            continue
        for arg in node.args:
            arg_str = ""
            try:
                arg_str = ast.unparse(arg)
            except Exception:
                pass
            if "// 2" in arg_str or "//2" in arg_str or "/ 2" in arg_str or "mid" in arg_str:
                return True
    return False


def _has_sort_call(func: ast.AST) -> bool:
    """Return True if a sort-related function/method is called inside the function."""
    for node in ast.walk(func):
        if not isinstance(node, ast.Call):
            continue
        name = ""
        if isinstance(node.func, ast.Name):
            name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            name = node.func.attr
        if name in SORT_CALLS:
            return True
    return False


def _complexity_rank(label: str) -> int:
    try:
        return COMPLEXITY_ORDER.index(label)
    except ValueError:
        return len(COMPLEXITY_ORDER)   # treat unknown as worst


def _severity_for(complexity: str) -> str:
    rank = _complexity_rank(complexity)
    if rank >= _complexity_rank("O(n³)"):
        return "High"
    if rank >= _complexity_rank("O(n²)"):
        return "Medium"
    return "Low"


def _suggestion_for(func_name: str, complexity: str) -> str:
    suggestions = {
        "O(n²)": (
            f"'{func_name}' appears to have quadratic complexity. Consider:\n"
            "  • Using a hash map / set to reduce inner lookups to O(1)\n"
            "  • Sorting the input once and using binary search\n"
            "  • Rewriting with a sliding-window or two-pointer technique"
        ),
        "O(n³)": (
            f"'{func_name}' appears to have cubic complexity. Consider:\n"
            "  • Dynamic programming to memoize overlapping sub-problems\n"
            "  • Matrix operations with numpy\n"
            "  • Divide-and-conquer algorithms"
        ),
        "O(n² log n)": (
            f"'{func_name}' sorts inside a nested loop. "
            "Pre-sort the data once before the loops."
        ),
    }
    return suggestions.get(
        complexity,
        f"Review the algorithm in '{func_name}' for opportunities to reduce complexity.",
    )

"""
engine.py
=========
The central orchestrator for the Smart Code Analyzer.

Workflow
--------
  1. Parse the source code into an AST (CodeParser)
  2. Run each analysis module independently
  3. Collect all issues into a single AnalysisResult
  4. Compute code metrics
  5. Estimate complexity per function
  6. Score the code
  7. Return the populated AnalysisResult for the reporter to render

All modules are called defensively — if one crashes it logs a warning and
the rest of the pipeline continues, so one buggy check never silences all others.
"""

import ast
import traceback
from typing import Optional

from analyzer.ast_parser      import CodeParser, AnalysisResult, Issue
from analyzer.unused_variables import detect_unused_variables
from analyzer.loop_analyzer    import detect_loop_issues
from analyzer.dead_code        import detect_dead_code
from analyzer.optimizations    import detect_optimizations
from analyzer.code_smells      import detect_code_smells
from analyzer.complexity       import estimate_complexity
from analyzer.scorer           import compute_score


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def analyze_code(source: str, filename: str = "<string>") -> AnalysisResult:
    """
    Analyze *source* (Python code string) and return a fully-populated
    AnalysisResult.

    Parameters
    ----------
    source   : Python source code as a string
    filename : Optional filename for display purposes

    Raises
    ------
    ValueError  — if the source has a syntax error (parse fails)
    """
    parser = CodeParser(source, filename=filename)
    result = AnalysisResult(filename=filename)

    # ---- Run every analysis module ----
    _run_module("Unused Variables",  detect_unused_variables, parser, result)
    _run_module("Loop Analysis",     detect_loop_issues,      parser, result)
    _run_module("Dead Code",         detect_dead_code,        parser, result)
    _run_module("Optimizations",     detect_optimizations,    parser, result)
    _run_module("Code Smells",       detect_code_smells,      parser, result)

    # ---- Complexity estimation ----
    try:
        complexity_map, complexity_issues = estimate_complexity(parser)
        result.complexity_info = complexity_map
        for issue in complexity_issues:
            result.add_issue(issue)
    except Exception as exc:
        _warn("Complexity Estimation", exc)

    # ---- Raw metrics (used by scorer & reporter) ----
    result.metrics = _collect_metrics(parser, result)

    # ---- Score ----
    try:
        compute_score(result)
    except Exception as exc:
        _warn("Scorer", exc)
        result.score = 0

    # Sort issues: High first, then Medium, then Low; within each by line number
    severity_rank = {"High": 0, "Medium": 1, "Low": 2}
    result.issues.sort(key=lambda i: (severity_rank.get(i.severity, 9), i.line))

    return result


def analyze_file(filepath: str) -> AnalysisResult:
    """
    Convenience wrapper — reads *filepath* from disk and analyzes it.
    """
    parser = CodeParser.from_file(filepath)
    return analyze_code(parser.source, filename=filepath)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _run_module(name: str, func, parser: CodeParser, result: AnalysisResult):
    """Run a detector function; catch and log exceptions so pipeline continues."""
    try:
        issues = func(parser)
        for issue in issues:
            result.add_issue(issue)
    except Exception as exc:
        _warn(name, exc)


def _collect_metrics(parser: CodeParser, result: AnalysisResult) -> dict:
    """
    Gather raw numerical metrics that the scorer and reporter use.
    None of these should throw — they're all defensive.
    """
    metrics: dict = {}

    functions = parser.get_functions()
    metrics["total_functions"] = len(functions)
    metrics["total_classes"]   = len(parser.get_classes())
    metrics["total_imports"]   = len(parser.get_imports())
    metrics["total_lines"]     = len(parser.lines)

    # Function line counts
    if functions:
        line_counts = [parser.function_line_count(f) for f in functions]
        metrics["max_function_lines"] = max(line_counts)
        metrics["avg_function_lines"] = round(sum(line_counts) / len(line_counts), 1)
    else:
        metrics["max_function_lines"] = 0
        metrics["avg_function_lines"] = 0

    # Docstring coverage
    total_public = 0
    documented   = 0
    for node in functions + parser.get_classes():
        name = getattr(node, "name", "")
        if name.startswith("_"):
            continue
        total_public += 1
        if ast.get_docstring(node):
            documented += 1
    metrics["docstring_coverage"] = (
        round(documented / total_public, 2) if total_public else 1.0
    )
    metrics["documented_items"] = documented
    metrics["total_public_items"] = total_public

    # Complexity summary
    if result.complexity_info:
        from analyzer.complexity import COMPLEXITY_ORDER, _complexity_rank
        worst = max(result.complexity_info.values(), key=_complexity_rank)
        metrics["worst_complexity"] = worst
    else:
        metrics["worst_complexity"] = "O(1)"

    return metrics


def _warn(module_name: str, exc: Exception):
    """Print a non-fatal warning to stderr."""
    import sys
    print(
        f"[WARN] Module '{module_name}' raised an exception and was skipped:\n"
        f"       {type(exc).__name__}: {exc}",
        file=sys.stderr,
    )

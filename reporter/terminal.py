"""
reporter/terminal.py
====================
Renders an AnalysisResult as a beautiful, colour-coded terminal report.

Uses only the standard library (no rich / colorama required).
ANSI escape codes are automatically disabled when output is not a TTY
(e.g., when piped to a file).
"""

import sys
import os
from analyzer.ast_parser import AnalysisResult, Issue
from analyzer.scorer     import score_summary


# ---------------------------------------------------------------------------
# ANSI colour helpers
# ---------------------------------------------------------------------------

def _supports_colour() -> bool:
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


_USE_COLOUR = _supports_colour()


class C:
    """ANSI colour codes (empty strings when colour is disabled)."""
    if _USE_COLOUR:
        RESET   = "\033[0m"
        BOLD    = "\033[1m"
        RED     = "\033[91m"
        YELLOW  = "\033[93m"
        GREEN   = "\033[92m"
        CYAN    = "\033[96m"
        MAGENTA = "\033[95m"
        BLUE    = "\033[94m"
        DIM     = "\033[2m"
    else:
        RESET = BOLD = RED = YELLOW = GREEN = CYAN = MAGENTA = BLUE = DIM = ""


SEVERITY_COLOUR = {
    "High":   C.RED,
    "Medium": C.YELLOW,
    "Low":    C.CYAN,
}

GRADE_COLOUR = {
    "A": C.GREEN,
    "B": C.GREEN,
    "C": C.YELLOW,
    "D": C.YELLOW,
    "F": C.RED,
}

WIDTH = 72   # report width in characters


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def print_report(result: AnalysisResult, verbose: bool = False) -> None:
    """
    Print the full analysis report to stdout.

    Parameters
    ----------
    result  : populated AnalysisResult from the engine
    verbose : if True, print extra raw metric details
    """
    _header(result)
    _score_section(result)
    _metrics_section(result, verbose)
    _complexity_section(result)
    _issues_section(result)
    _footer(result)


def format_report(result: AnalysisResult, verbose: bool = False) -> str:
    """Same as print_report but returns the output as a string (no colour)."""
    import io
    old_stdout = sys.stdout
    sys.stdout = io.StringIO()
    # Temporarily disable colour
    global _USE_COLOUR
    _orig = _USE_COLOUR
    _USE_COLOUR = False
    try:
        print_report(result, verbose)
        output = sys.stdout.getvalue()
    finally:
        sys.stdout = old_stdout
        _USE_COLOUR = _orig
    return output


# ---------------------------------------------------------------------------
# Sections
# ---------------------------------------------------------------------------

def _header(result: AnalysisResult):
    _rule("=")
    _center(f"SMART CODE ANALYZER — REPORT")
    _center(f"File: {result.filename}")
    _rule("=")
    print()


def _score_section(result: AnalysisResult):
    from analyzer.scorer import _grade
    grade, label = _grade(result.score)
    gc = GRADE_COLOUR.get(grade, C.RESET)

    _section_title("CODE QUALITY SCORE")
    bar = _score_bar(result.score)
    print(f"  Score : {gc}{C.BOLD}{result.score}/100{C.RESET}  {bar}")
    print(f"  Grade : {gc}{C.BOLD}{grade}{C.RESET}  {label}")
    print()


def _score_bar(score: int, width: int = 30) -> str:
    filled = round(score / 100 * width)
    if score >= 75:
        colour = C.GREEN
    elif score >= 50:
        colour = C.YELLOW
    else:
        colour = C.RED
    bar = colour + "█" * filled + C.DIM + "░" * (width - filled) + C.RESET
    return f"[{bar}]"


def _metrics_section(result: AnalysisResult, verbose: bool):
    m = result.metrics
    _section_title("METRICS")
    rows = [
        ("Total lines",       m.get("total_lines", "?")),
        ("Functions",         m.get("total_functions", "?")),
        ("Classes",           m.get("total_classes", "?")),
        ("Imports",           m.get("total_imports", "?")),
        ("Max function lines",m.get("max_function_lines", "?")),
        ("Avg function lines",m.get("avg_function_lines", "?")),
        ("Docstring coverage",f"{int(m.get('docstring_coverage', 0)*100)}%"),
        ("Worst complexity",  m.get("worst_complexity", "?")),
    ]
    for label, value in rows:
        print(f"  {label:<25} {C.BOLD}{value}{C.RESET}")
    print()


def _complexity_section(result: AnalysisResult):
    if not result.complexity_info:
        return
    _section_title("COMPLEXITY ESTIMATES")
    for func_name, complexity in sorted(result.complexity_info.items()):
        colour = _complexity_colour(complexity)
        print(f"  {func_name:<35} {colour}{complexity}{C.RESET}")
    print()


def _complexity_colour(c: str) -> str:
    if c in ("O(1)", "O(log n)"):
        return C.GREEN
    if c in ("O(n)", "O(n log n)"):
        return C.CYAN
    if c == "O(n²)":
        return C.YELLOW
    return C.RED


def _issues_section(result: AnalysisResult):
    _section_title(f"ISSUES FOUND  ({result.total_issues} total)")

    if not result.issues:
        print(f"  {C.GREEN}✓ No issues detected!{C.RESET}")
        print()
        return

    # Group by severity
    for severity in ("High", "Medium", "Low"):
        group = result.issues_by_severity(severity)
        if not group:
            continue
        sc = SEVERITY_COLOUR[severity]
        print(f"\n  {sc}{C.BOLD}━━ {severity.upper()} ({len(group)}) ━━{C.RESET}")
        for issue in group:
            _print_issue(issue)

    print()


def _print_issue(issue: Issue):
    sc = SEVERITY_COLOUR.get(issue.severity, C.RESET)

    # Category + line
    print(f"\n  {C.BOLD}[{issue.category}]{C.RESET}  "
          f"{C.DIM}line {issue.line}{C.RESET}")

    # Message
    _wrap_print(f"  ⚠  {issue.message}", indent=5)

    # Code snippet
    if issue.code_snippet:
        print(f"  {C.DIM}│ {issue.code_snippet.strip()}{C.RESET}")

    # Suggestion
    suggestion_lines = issue.suggestion.splitlines()
    print(f"  {C.GREEN}✦ Fix:{C.RESET} {suggestion_lines[0]}")
    for line in suggestion_lines[1:]:
        print(f"        {line}")


def _footer(result: AnalysisResult):
    _rule("-")
    print(f"  {score_summary(result)}")
    _rule("-")
    print()


# ---------------------------------------------------------------------------
# Formatting utilities
# ---------------------------------------------------------------------------

def _rule(char: str = "-"):
    print(C.DIM + char * WIDTH + C.RESET)


def _center(text: str):
    print(C.BOLD + text.center(WIDTH) + C.RESET)


def _section_title(title: str):
    print(f"{C.MAGENTA}{C.BOLD}▶ {title}{C.RESET}")
    print(C.DIM + "  " + "─" * (WIDTH - 4) + C.RESET)


def _wrap_print(text: str, indent: int = 0, max_width: int = WIDTH):
    """Naive word-wrap respecting a maximum line width."""
    words = text.split()
    line  = " " * indent
    for word in words:
        if len(line) + len(word) + 1 > max_width:
            print(line)
            line = " " * indent + word
        else:
            line = (line + " " + word).lstrip() if line.strip() == "" else line + " " + word
    if line.strip():
        print(line)

"""
scorer.py
=========
Computes an overall code quality score (0-100) based on the issues found.

Scoring model
-------------
  Start at 100.
  Deduct points per issue based on severity:
    High   → -10 points each (capped at -50)
    Medium → -5  points each (capped at -30)
    Low    → -2  points each (capped at -20)

  Additional bonuses / penalties based on raw metrics:
    - High average function complexity → extra deduction
    - Good docstring coverage → small bonus
    - Clean import list → small bonus

Final score is clamped to [0, 100] and bucketed into grades:
  90-100 → A  (Excellent)
  75-89  → B  (Good)
  60-74  → C  (Acceptable)
  40-59  → D  (Needs Work)
   0-39  → F  (Poor)
"""

from typing import List
from analyzer.ast_parser import AnalysisResult, Issue

# ---------------------------------------------------------------------------
# Deduction tables
# ---------------------------------------------------------------------------

SEVERITY_DEDUCTIONS = {
    "High":   10,
    "Medium":  5,
    "Low":     2,
}

SEVERITY_CAPS = {
    "High":   50,
    "Medium": 30,
    "Low":    20,
}

GRADE_THRESHOLDS = [
    (90, "A", "Excellent — production-ready quality"),
    (75, "B", "Good — minor improvements recommended"),
    (60, "C", "Acceptable — several issues need attention"),
    (40, "D", "Needs Work — significant refactoring required"),
    ( 0, "F", "Poor — code has critical issues"),
]


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def compute_score(result: AnalysisResult) -> dict:
    """
    Compute the quality score and attach it to *result*.
    Returns a detailed scoring breakdown dict.
    """
    score = 100
    breakdown: dict = {
        "start": 100,
        "deductions": {},
        "bonuses": {},
        "raw_deductions": 0,
        "raw_bonuses": 0,
    }

    # ---- Severity-based deductions ----
    for severity in ("High", "Medium", "Low"):
        group = result.issues_by_severity(severity)
        raw   = len(group) * SEVERITY_DEDUCTIONS[severity]
        capped = min(raw, SEVERITY_CAPS[severity])
        breakdown["deductions"][severity] = {
            "count": len(group),
            "per_issue": SEVERITY_DEDUCTIONS[severity],
            "total_raw": raw,
            "total_capped": capped,
        }
        breakdown["raw_deductions"] += capped
        score -= capped

    # ---- Metric-based bonuses ----
    bonus = _compute_bonus(result)
    breakdown["bonuses"] = bonus
    bonus_total = sum(bonus.values())
    breakdown["raw_bonuses"] = bonus_total
    score += bonus_total

    # ---- Clamp ----
    score = max(0, min(100, score))
    result.score = score

    # ---- Grade ----
    grade, label = _grade(score)
    breakdown["final_score"] = score
    breakdown["grade"]       = grade
    breakdown["grade_label"] = label

    return breakdown


# ---------------------------------------------------------------------------
# Bonus calculation
# ---------------------------------------------------------------------------

def _compute_bonus(result: AnalysisResult) -> dict:
    bonus: dict = {}
    metrics = result.metrics

    # Bonus: no High-severity issues at all
    if not result.issues_by_severity("High"):
        bonus["no_high_severity"] = 5

    # Bonus: docstring coverage
    doc_coverage = metrics.get("docstring_coverage", 0.0)   # 0.0 – 1.0
    if doc_coverage >= 0.9:
        bonus["full_docstrings"] = 3
    elif doc_coverage >= 0.7:
        bonus["good_docstrings"] = 1

    # Bonus: all functions are short
    max_func_lines = metrics.get("max_function_lines", 0)
    if max_func_lines <= 20:
        bonus["short_functions"] = 2

    # Bonus: no unused imports
    from analyzer.dead_code import detect_dead_code   # avoid circular at module level
    unused_imports = [
        i for i in result.issues if i.category == "Unused Import"
    ]
    if not unused_imports:
        bonus["clean_imports"] = 1

    return bonus


# ---------------------------------------------------------------------------
# Grade helper
# ---------------------------------------------------------------------------

def _grade(score: int):
    for threshold, grade, label in GRADE_THRESHOLDS:
        if score >= threshold:
            return grade, label
    return "F", "Poor — code has critical issues"


# ---------------------------------------------------------------------------
# Human-readable summary line
# ---------------------------------------------------------------------------

def score_summary(result: AnalysisResult) -> str:
    grade, label = _grade(result.score)
    high   = len(result.issues_by_severity("High"))
    medium = len(result.issues_by_severity("Medium"))
    low    = len(result.issues_by_severity("Low"))
    return (
        f"Score: {result.score}/100  Grade: {grade}  ({label})\n"
        f"Issues: {result.total_issues} total  "
        f"[High: {high}  Medium: {medium}  Low: {low}]"
    )

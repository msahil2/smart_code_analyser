"""
reporter/json_reporter.py
=========================
Serialises an AnalysisResult to JSON for use by the Flask web app,
CI pipelines, or any tool that needs machine-readable output.
"""

import json
from analyzer.ast_parser import AnalysisResult


def to_dict(result: AnalysisResult) -> dict:
    """Convert an AnalysisResult to a plain Python dict (JSON-serialisable)."""
    return {
        "filename": result.filename,
        "score":    result.score,
        "metrics":  result.metrics,
        "complexity": result.complexity_info,
        "summary": {
            "total":  result.total_issues,
            "high":   len(result.issues_by_severity("High")),
            "medium": len(result.issues_by_severity("Medium")),
            "low":    len(result.issues_by_severity("Low")),
        },
        "issues": [
            {
                "category":     issue.category,
                "message":      issue.message,
                "line":         issue.line,
                "severity":     issue.severity,
                "suggestion":   issue.suggestion,
                "code_snippet": issue.code_snippet,
            }
            for issue in result.issues
        ],
    }


def to_json(result: AnalysisResult, indent: int = 2) -> str:
    """Convert an AnalysisResult to a JSON string."""
    return json.dumps(to_dict(result), indent=indent, ensure_ascii=False)


def save_json(result: AnalysisResult, filepath: str) -> None:
    """Write the JSON report to *filepath*."""
    with open(filepath, "w", encoding="utf-8") as fh:
        fh.write(to_json(result))
    print(f"[JSON] Report saved → {filepath}")

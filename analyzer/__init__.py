"""
analyzer package
================
Exposes the public API for the Smart Code Analyzer engine.
"""

from analyzer.engine import analyze_code, analyze_file
from analyzer.ast_parser import AnalysisResult, Issue

__all__ = ["analyze_code", "analyze_file", "AnalysisResult", "Issue"]

"""
reporter package
================
Contains output formatters for different targets:
  terminal    — colourised CLI output
  json_reporter — machine-readable JSON
"""

from reporter.terminal      import print_report, format_report
from reporter.json_reporter import to_json, to_dict, save_json

__all__ = ["print_report", "format_report", "to_json", "to_dict", "save_json"]

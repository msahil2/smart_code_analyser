#!/usr/bin/env python3
"""
cli.py
======
Command-line interface for the Smart Code Analyzer.

Usage examples
--------------
  # Analyse a file (terminal report)
  python cli.py mycode.py

  # Analyse a file and save JSON report
  python cli.py mycode.py --json report.json

  # Analyse inline code snippet
  python cli.py --code "x = 1\nfor i in range(10):\n    pass"

  # Show verbose metrics
  python cli.py mycode.py --verbose

  # Fail with exit code 1 if score is below threshold
  python cli.py mycode.py --min-score 70
"""

import sys
import os
import argparse
import textwrap

# Make sure project root is on the path when running as a script
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from analyzer.engine     import analyze_code, analyze_file
from reporter.terminal   import print_report
from reporter.json_reporter import save_json, to_json


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="smart-analyzer",
        description="Smart Code Analyzer — static analysis & bug detection for Python",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Examples:
              python cli.py  mycode.py
              python cli.py  mycode.py  --json report.json
              python cli.py  --code "import os\\nx = 1"
              python cli.py  mycode.py  --min-score 80
        """),
    )

    # ---- Input (mutually exclusive) ----
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument(
        "file",
        nargs="?",
        metavar="FILE",
        help="Path to a Python (.py) file to analyse.",
    )
    source_group.add_argument(
        "--code",
        metavar="SOURCE",
        help="Inline Python code string to analyse (use \\n for newlines).",
    )

    # ---- Output options ----
    parser.add_argument(
        "--json",
        metavar="OUTPUT_FILE",
        help="Also save a JSON report to OUTPUT_FILE.",
    )
    parser.add_argument(
        "--json-only",
        action="store_true",
        help="Print the JSON report to stdout instead of the terminal report.",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Show extended metric details in the terminal report.",
    )

    # ---- Quality gate ----
    parser.add_argument(
        "--min-score",
        type=int,
        metavar="N",
        default=0,
        help=(
            "Exit with code 1 if the quality score is below N (0-100). "
            "Useful for CI pipelines."
        ),
    )

    return parser


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = _build_parser()
    args   = parser.parse_args()

    # ---- Load source ----
    try:
        if args.file:
            result = analyze_file(args.file)
        else:
            # Unescape \n literals when passed from the shell
            source = args.code.replace("\\n", "\n").replace("\\t", "\t")
            result = analyze_code(source, filename="<inline>")
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(2)
    except ValueError as exc:         # syntax error in source
        print(f"Syntax Error: {exc}", file=sys.stderr)
        sys.exit(2)

    # ---- Render output ----
    if args.json_only:
        print(to_json(result))
    else:
        print_report(result, verbose=args.verbose)

    if args.json:
        save_json(result, args.json)

    # ---- Quality gate ----
    if args.min_score and result.score < args.min_score:
        print(
            f"\n[FAIL] Score {result.score} is below the required minimum of "
            f"{args.min_score}.",
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()

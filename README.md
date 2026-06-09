# ⚡ Smart Code Analyzer

A fully-featured, modular **Python static analysis tool** built with zero heavy dependencies. 
It uses the standard-library `ast` module to parse and inspect Python code, detects bugs, 
identifies code smells, estimates complexity, scores your code, and prints a clean 
human-readable report — all from the CLI or a Flask web app.

---

## 📁 Folder Structure

```
smart_code_analyzer/
│
├── analyzer/                    # Core analysis engine (pure stdlib)
│   ├── __init__.py              # Public API: analyze_code(), analyze_file()
│   ├── ast_parser.py            # AST parsing, Issue & AnalysisResult dataclasses
│   ├── unused_variables.py      # Detect assigned-but-never-read names
│   ├── loop_analyzer.py         # Infinite loops, deep nesting, range(len()), etc.
│   ├── dead_code.py             # Unreachable code, unused imports & functions
│   ├── optimizations.py         # Bare except, open(), redundant bools, etc.
│   ├── code_smells.py           # Long funcs, magic numbers, deep nesting, etc.
│   ├── complexity.py            # Big-O time complexity estimation per function
│   ├── engine.py                # Orchestrator — calls all modules, collects results
│   └── scorer.py                # Quality score (0-100) + grade system
│
├── reporter/                    # Output formatters
│   ├── __init__.py
│   ├── terminal.py              # Colourised, structured CLI report
│   └── json_reporter.py         # Machine-readable JSON output
│
├── web/                         # Flask web interface
│   └── app.py                   # Self-contained Flask app (HTML embedded)
│
├── tests/
│   ├── test_analyzer.py         # 43 unit tests covering every module
│   └── sample_buggy.py          # Intentionally broken code for demo/testing
│
├── cli.py                       # CLI entry point (argparse)
├── requirements.txt             # Flask + pytest (stdlib core needs nothing)
└── README.md
```

---

## 🚀 Quick Start

### Install (no heavy deps for CLI)
```bash
# Clone or copy the project
cd smart_code_analyzer

# CLI works with zero external packages:
python cli.py tests/sample_buggy.py

# For the web app, install Flask:
pip install flask
```

### CLI Usage

```bash
# Analyse a .py file
python cli.py mycode.py

# Show extended metrics
python cli.py mycode.py --verbose

# Save a JSON report (for CI or dashboards)
python cli.py mycode.py --json report.json

# Print ONLY JSON (pipe-friendly)
python cli.py mycode.py --json-only

# Analyse inline code
python cli.py --code "x = 1\nfor i in range(len(x)):\n    pass"

# Quality gate: exit code 1 if score < 70 (great for CI/CD)
python cli.py mycode.py --min-score 70
```

### Web App

```bash
pip install flask
python web/app.py
# → Open http://localhost:5000
```

### Python API

```python
from analyzer import analyze_code, analyze_file
from reporter import print_report, to_json

# From a string
result = analyze_code("""
def greet(name):
    msg = "Hello"   # unused variable
    print(f"Hi {name}")
""")

# From a file
result = analyze_file("mycode.py")

# Print terminal report
print_report(result)

# Get JSON string
print(to_json(result))

# Access data directly
print(result.score)           # 0-100
print(result.total_issues)
for issue in result.issues:
    print(issue.category, issue.severity, issue.line, issue.message)
```

### Run Tests

```bash
python tests/test_analyzer.py         # standalone (no pytest needed)
python -m pytest tests/ -v            # with pytest
```

---

## 🧠 Module-by-Module Explanation

### `analyzer/ast_parser.py` — The Foundation

Every module in the project depends on this. It:
- Parses Python source (from a file or string) into an `ast.Module` tree
- Exposes `CodeParser` — a helper class with methods like `get_functions()`,
  `max_loop_depth()`, `collect_stored_names()`, `get_line(n)`
- Defines `Issue` (one detected problem) and `AnalysisResult` (all issues + score + metrics)

**Key design decision**: The `Issue` dataclass is the *lingua franca* of the system. 
Every detector returns `List[Issue]`. Nothing is hardcoded — severity and suggestions 
are computed dynamically from the AST.

---

### `analyzer/unused_variables.py`

**Strategy**: Walk every function scope and the module-level scope.
Collect all *stored* names (assignments, for-targets, parameters, exception aliases).
Collect all *loaded* names (reads/references). Any stored name with no corresponding
load = unused variable.

**Special cases handled**:
- `_underscore` prefixed names → intentionally ignored (Python convention)
- `self`, `cls` → excluded from parameter checks
- `x += 1` → counted as *both* a store and a load (augmented assignment reads x first)
- Exception aliases (`except E as e`) → flagged if never referenced

---

### `analyzer/loop_analyzer.py`

Five detectors in one module:

| Pattern | Severity | Detection Method |
|---|---|---|
| `while True:` with no break/return | High | Checks test node is `Constant(True)`, walks body for Break/Return |
| `while True:` with break (risky) | Low | Same, but break IS found |
| Deeply nested loops (≥3 levels) | Medium/High | Recursive depth counter |
| `range(len(x))` | Low | Pattern-match on For.iter Call node |
| `s += "..."` inside loop | Medium | Scan AugAssign inside loop body |
| `lst.remove()` while iterating | High | Match `.remove/.append` on iterable name |

---

### `analyzer/dead_code.py`

Four detectors:

1. **Unreachable after jump** — Walks every statement block; as soon as a 
   `Return/Raise/Break/Continue` is found, any non-trivial following statement is dead.

2. **Constant conditions** — `if False:` → body is dead. `if True:` → else is dead.

3. **Unused functions** — Collects every defined function name, collects every called 
   name (including indirect uses like `map(func, data)`), flags the difference.
   Skips: dunder methods, decorated functions, common entry points (`main`, `run`).

4. **Unused imports** — Collects all imported local names; flags any not appearing in
   a Load context anywhere in the file. Handles `import X`, `from X import Y`, 
   and `as` aliases. Skips `import *`.

---

### `analyzer/optimizations.py`

| Check | What it catches | Fix |
|---|---|---|
| Repeated calls in loop | `len(data)` called 3× per iteration | Cache before loop |
| Append loop | `for x in lst: result.append(f(x))` | Use list comprehension |
| List membership | `x in [a, b, c, d, e]` | Use `{a, b, c, d, e}` (set) |
| open() without `with` | File handle may leak on exception | Use `with open(...) as f` |
| Redundant bool compare | `if x == True:` | Use `if x:` |
| Bare `except:` | Catches SystemExit, KeyboardInterrupt | Specify exception types |

---

### `analyzer/code_smells.py`

| Smell | Threshold | Severity |
|---|---|---|
| Long function | > 50 lines | Medium/High |
| Too many parameters | > 5 params | Medium |
| Too many local variables | > 15 names | Low |
| Magic numbers | any unexplained float/int literal | Low |
| Deep if-nesting | ≥ 4 levels | Medium |
| Missing docstrings | public functions/classes | Low |
| Duplicate consecutive statements | 2 identical adjacent stmts | Medium |

---

### `analyzer/complexity.py`

Estimates Big-O complexity per function using structural heuristics:

```
No loops, no recursion              →  O(1)
Single loop                         →  O(n)
Single loop + sort inside           →  O(n log n)
Two nested loops                    →  O(n²)
Three nested loops                  →  O(n³)
Recursive + halving argument        →  O(log n)   [binary search pattern]
Recursive + loop                    →  O(n log n) [merge sort pattern]
```

The halving detection looks for `// 2`, `/ 2`, or `mid` in recursive call arguments.

---

### `analyzer/engine.py`

The orchestrator. Calls each module in order, catches individual module exceptions 
(so one buggy check never silences others), collects all issues, computes raw metrics, 
then calls the scorer.

```python
# Pipeline order
detect_unused_variables(parser)   → issues
detect_loop_issues(parser)        → issues
detect_dead_code(parser)          → issues
detect_optimizations(parser)      → issues
detect_code_smells(parser)        → issues
estimate_complexity(parser)       → (complexity_map, issues)
_collect_metrics(parser, result)  → result.metrics dict
compute_score(result)             → result.score (0-100)
```

Issues are sorted: High → Medium → Low, then by line number within each group.

---

### `analyzer/scorer.py`

Scoring model:
```
Start:  100 points

Deductions (capped per severity group):
  High issues:   -10 each  (max -50)
  Medium issues: -5  each  (max -30)
  Low issues:    -2  each  (max -20)

Bonuses:
  +5  No High-severity issues at all
  +3  Docstring coverage ≥ 90%
  +2  All functions ≤ 20 lines
  +1  No unused imports
  +1  Docstring coverage ≥ 70%

Grades:
  90-100 → A  Excellent
  75-89  → B  Good
  60-74  → C  Acceptable
  40-59  → D  Needs Work
   0-39  → F  Poor
```

---

### `reporter/terminal.py`

Renders the full report with ANSI colour codes (auto-disabled when not a TTY):
- Score bar (█████░░░░░)
- Metrics table
- Per-function complexity table
- Issues grouped by severity with code snippets and fix suggestions

### `reporter/json_reporter.py`

Serialises `AnalysisResult` to a JSON dict for use by:
- The Flask web app (`/analyze` POST endpoint)
- CI pipeline artefact storage
- Custom dashboards

---

## 📊 Sample Output

```
========================================================================
                  SMART CODE ANALYZER — REPORT
                  File: tests/sample_buggy.py
========================================================================

▶ CODE QUALITY SCORE
  Score : 20/100  [██████░░░░░░░░░░░░░░░░░░░░░░░░]
  Grade : F  Poor — code has critical issues

▶ METRICS
  Total lines               221
  Functions                 15
  Worst complexity          O(n²)
  Docstring coverage        7%

▶ COMPLEXITY ESTIMATES
  find_duplicates                     O(n²)    ← flagged
  double_items                        O(n)
  calculate_total                     O(1)

▶ ISSUES FOUND  (81 total)

  ━━ HIGH (3) ━━

  [Infinite Loop]  line 36
  ⚠  'while True:' at line 36 has no reachable 'break' or 'return'
  │ while True:
  ✦ Fix: Add a 'break' or rewrite with a proper condition.

  [Mutation During Iteration]  line 83
  ⚠  'numbers.remove(...)' modifies 'numbers' while iterating
  │ numbers.remove(n)
  ✦ Fix: Iterate over a copy: 'for item in numbers[:]:'

  [Bad Practice]  line 150
  ⚠  Bare 'except:' catches ALL exceptions including SystemExit
  │ except:
  ✦ Fix: Use 'except ValueError:' or 'except Exception:'
```

---

## 🌐 Flask Web App

The web app at `web/app.py` provides:

| Route | Method | Description |
|---|---|---|
| `/` | GET | Browser-based code editor + results panel |
| `/analyze` | POST JSON `{code: "..."}` | Returns full JSON analysis |
| `/health` | GET | `{"status": "ok"}` health check |

The UI features:
- Dark-themed split-pane layout (editor left, results right)
- Real-time line counter + Tab key support
- Colour-coded score circle (green/yellow/red)
- Per-severity issue cards with code snippets and fix suggestions
- Complexity table with colour coding

---

## 🔮 Future Improvements

### Analysis Depth
- **Cross-file analysis** — track imported symbols across multiple files
- **Type-aware checks** — integrate `mypy` AST for type-based dead code
- **Dataflow analysis** — track variable values through branches (not just scopes)
- **Security checks** — `eval()`, `exec()`, `pickle.loads()`, SQL injection patterns
- **Async/await patterns** — detect unawaited coroutines, blocking calls in async context

### Scoring & Reporting
- **Historical trending** — store scores in SQLite, show score-over-time charts
- **Per-module breakdown** — score each file in a project independently
- **HTML report** — generate a static self-contained HTML report file
- **GitHub Actions integration** — post analysis as PR comment

### Developer Experience
- **`# noqa: category`** suppression comments (like flake8)
- **Config file** (`.analyzerrc` or `pyproject.toml`) for custom thresholds
- **Auto-fix mode** — apply safe fixes (unused import removal, `==True` → bare bool)
- **VS Code extension** — inline annotations as you type
- **Watch mode** — `python cli.py --watch mycode.py` re-analyzes on save

### Performance
- **Parallel analysis** — `concurrent.futures.ProcessPoolExecutor` for large codebases
- **Incremental analysis** — only re-analyze changed files (use file hashes)
- **Large file streaming** — handle files > 10 MB without loading all into memory

---

## 🧪 Running the Full Test Suite

```bash
$ python tests/test_analyzer.py

test_valid_parse ... ok
test_syntax_error_raises ... ok
test_detects_unused_local ... ok
test_detects_infinite_loop_no_break ... ok
test_unreachable_after_return ... ok
test_no_loops_is_O1 ... ok
test_nested_loops_is_On2 ... ok
test_high_issues_reduce_score ... ok
test_analyze_buggy_file ... ok
... (43 tests total)

Ran 43 tests in 0.037s
OK
```

---

## 📜 License

MIT — free for personal and commercial use.

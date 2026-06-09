"""
ast_parser.py
=============
Core module responsible for parsing Python source code into an AST (Abstract Syntax Tree).
Provides helper methods used by all other analyzer modules.

Design philosophy:
  - Single Responsibility: only parses code and exposes tree-walking utilities
  - Raises meaningful errors for invalid syntax
  - Supports both file-based and string-based input
"""

import ast
from typing import List, Optional, Generator, Type, Union
from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Data class that travels through the entire analysis pipeline
# ---------------------------------------------------------------------------

@dataclass
class Issue:
    """Represents a single detected issue in the code."""
    category: str              # e.g. "Unused Variable", "Infinite Loop"
    message: str               # human-readable description
    line: int                  # 1-based line number (0 = file-level)
    severity: str              # "Low" | "Medium" | "High"
    suggestion: str            # actionable fix recommendation
    code_snippet: str = ""     # optional: the offending line(s)

    def __post_init__(self):
        valid = {"Low", "Medium", "High"}
        if self.severity not in valid:
            raise ValueError(f"severity must be one of {valid}")


@dataclass
class AnalysisResult:
    """Aggregates every issue found across all analyzer modules."""
    filename: str = "<string>"
    issues: List[Issue] = field(default_factory=list)
    score: int = 100           # filled in by scorer.py
    complexity_info: dict = field(default_factory=dict)  # per-function complexity
    metrics: dict = field(default_factory=dict)           # raw metrics

    def add_issue(self, issue: Issue):
        self.issues.append(issue)

    def issues_by_severity(self, severity: str) -> List[Issue]:
        return [i for i in self.issues if i.severity == severity]

    @property
    def total_issues(self) -> int:
        return len(self.issues)


# ---------------------------------------------------------------------------
# Core parser class
# ---------------------------------------------------------------------------

class CodeParser:
    """
    Parses Python source code into an AST and exposes tree-walking helpers
    that every analyzer module relies on.

    Usage
    -----
    parser = CodeParser.from_file("mycode.py")
    parser = CodeParser.from_string("x = 1\\nprint(x)")
    """

    def __init__(self, source: str, filename: str = "<string>"):
        self.source: str = source
        self.filename: str = filename
        self.lines: List[str] = source.splitlines()
        self.tree: Optional[ast.Module] = None
        self._parse()

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------

    @classmethod
    def from_file(cls, filepath: str) -> "CodeParser":
        """Read source from disk and return a CodeParser."""
        try:
            with open(filepath, "r", encoding="utf-8") as fh:
                source = fh.read()
        except FileNotFoundError:
            raise FileNotFoundError(f"File not found: {filepath}")
        except PermissionError:
            raise PermissionError(f"Cannot read file: {filepath}")
        return cls(source, filename=filepath)

    @classmethod
    def from_string(cls, source: str) -> "CodeParser":
        """Wrap raw source code and return a CodeParser."""
        return cls(source)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _parse(self):
        """Parse source into AST; raise ValueError on syntax errors."""
        try:
            self.tree = ast.parse(self.source, filename=self.filename)
        except SyntaxError as exc:
            raise ValueError(
                f"Syntax error at line {exc.lineno}: {exc.msg}\n"
                f"  >> {exc.text}"
            ) from exc

    # ------------------------------------------------------------------
    # Tree-walking utilities (used by all analyzer modules)
    # ------------------------------------------------------------------

    def walk(self) -> Generator[ast.AST, None, None]:
        """Yield every node in the entire AST."""
        yield from ast.walk(self.tree)

    def nodes_of_type(self, *node_types: Type[ast.AST]) -> List[ast.AST]:
        """Return all nodes that are instances of the given AST types."""
        return [n for n in ast.walk(self.tree) if isinstance(n, node_types)]

    def get_functions(self) -> List[Union[ast.FunctionDef, ast.AsyncFunctionDef]]:
        """Return all function definitions (sync and async)."""
        return self.nodes_of_type(ast.FunctionDef, ast.AsyncFunctionDef)

    def get_classes(self) -> List[ast.ClassDef]:
        """Return all class definitions."""
        return self.nodes_of_type(ast.ClassDef)

    def get_imports(self) -> List[Union[ast.Import, ast.ImportFrom]]:
        """Return all import statements."""
        return self.nodes_of_type(ast.Import, ast.ImportFrom)

    def get_calls(self) -> List[ast.Call]:
        """Return all function/method call nodes."""
        return self.nodes_of_type(ast.Call)

    def get_line(self, lineno: int) -> str:
        """Return the source line (1-based). Returns '' if out of range."""
        if 1 <= lineno <= len(self.lines):
            return self.lines[lineno - 1].rstrip()
        return ""

    def get_lines(self, start: int, end: int) -> List[str]:
        """Return source lines from start to end (both 1-based, inclusive)."""
        return self.lines[start - 1 : end]

    def function_line_count(self, func: Union[ast.FunctionDef, ast.AsyncFunctionDef]) -> int:
        """Return the number of source lines occupied by a function."""
        if hasattr(func, "end_lineno") and func.end_lineno:
            return func.end_lineno - func.lineno + 1
        # Fallback for Python < 3.8
        return sum(1 for n in ast.walk(func) if hasattr(n, "lineno"))

    def get_child_statements(self, node: ast.AST) -> List[ast.stmt]:
        """
        Return the direct child statements of a compound node
        (FunctionDef, If, For, While, With, Try, etc.).
        """
        for attr in ("body", "orelse", "handlers", "finalbody"):
            stmts = getattr(node, attr, None)
            if stmts and isinstance(stmts, list):
                return stmts
        return []

    # ------------------------------------------------------------------
    # Scope / name helpers
    # ------------------------------------------------------------------

    def collect_stored_names(self, scope: ast.AST) -> dict:
        """
        Collect every Name/arg that is *assigned* (Store context) within
        the given scope node.
        Returns {name: [lineno, ...]} mapping.
        """
        stored: dict = {}
        for node in ast.walk(scope):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                stored.setdefault(node.id, []).append(node.lineno)
            elif isinstance(node, ast.arg):
                stored.setdefault(node.arg, []).append(node.lineno)
        return stored

    def collect_loaded_names(self, scope: ast.AST) -> set:
        """
        Collect every Name that is *read* (Load context) within the given
        scope node.  Returns a set of name strings.
        """
        loaded: set = set()
        for node in ast.walk(scope):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                loaded.add(node.id)
        return loaded

    # ------------------------------------------------------------------
    # Loop depth helpers
    # ------------------------------------------------------------------

    def max_loop_depth(self, node: ast.AST) -> int:
        """
        Calculate the maximum nesting depth of for/while loops inside *node*.
        Depth 0 means no loops; depth 2 means a loop inside a loop.
        """
        return self._loop_depth(node, 0)

    def _loop_depth(self, node: ast.AST, current: int) -> int:
        is_loop = isinstance(node, (ast.For, ast.While))
        depth = current + (1 if is_loop else 0)
        children = list(ast.iter_child_nodes(node))
        if not children:
            return depth
        return max((self._loop_depth(child, depth) for child in children), default=depth)

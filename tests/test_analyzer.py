"""
tests/test_analyzer.py
======================
Unit tests for every analyzer module.
Run with:  python -m pytest tests/ -v
       or: python tests/test_analyzer.py
"""

import sys
import os
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from analyzer.ast_parser       import CodeParser, Issue
from analyzer.unused_variables import detect_unused_variables
from analyzer.loop_analyzer    import detect_loop_issues
from analyzer.dead_code        import detect_dead_code
from analyzer.optimizations    import detect_optimizations
from analyzer.code_smells      import detect_code_smells
from analyzer.complexity       import estimate_complexity
from analyzer.engine           import analyze_code
from analyzer.scorer           import compute_score


def _categories(issues):
    return {i.category for i in issues}

def _severities(issues):
    return [i.severity for i in issues]


# ---------------------------------------------------------------------------
# CodeParser tests
# ---------------------------------------------------------------------------

class TestCodeParser(unittest.TestCase):

    def test_valid_parse(self):
        p = CodeParser.from_string("x = 1\nprint(x)")
        self.assertIsNotNone(p.tree)

    def test_syntax_error_raises(self):
        with self.assertRaises(ValueError):
            CodeParser.from_string("def broken(:")

    def test_get_functions(self):
        p = CodeParser.from_string("def foo(): pass\ndef bar(): pass")
        self.assertEqual(len(p.get_functions()), 2)

    def test_get_line(self):
        p = CodeParser.from_string("x = 1\ny = 2\nz = 3")
        self.assertEqual(p.get_line(2), "y = 2")

    def test_loop_depth_single(self):
        p = CodeParser.from_string("def f():\n    for i in range(10): pass")
        funcs = p.get_functions()
        self.assertEqual(p.max_loop_depth(funcs[0]), 1)

    def test_loop_depth_nested(self):
        code = "def f():\n    for i in range(10):\n        for j in range(10): pass"
        p = CodeParser.from_string(code)
        self.assertEqual(p.max_loop_depth(p.get_functions()[0]), 2)

    def test_file_not_found(self):
        with self.assertRaises(FileNotFoundError):
            CodeParser.from_file("/nonexistent/path/file.py")


# ---------------------------------------------------------------------------
# Unused Variables tests
# ---------------------------------------------------------------------------

class TestUnusedVariables(unittest.TestCase):

    def test_detects_unused_local(self):
        code = "def f():\n    x = 1\n    return 42"
        p = CodeParser.from_string(code)
        issues = detect_unused_variables(p)
        self.assertTrue(any(i.category == "Unused Variable" for i in issues))

    def test_no_false_positive_when_used(self):
        code = "def f():\n    x = 1\n    return x"
        p = CodeParser.from_string(code)
        issues = detect_unused_variables(p)
        self.assertFalse(any("'x'" in i.message for i in issues))

    def test_underscore_prefix_ignored(self):
        code = "def f():\n    _unused = 99\n    return 0"
        p = CodeParser.from_string(code)
        issues = detect_unused_variables(p)
        self.assertFalse(any("'_unused'" in i.message for i in issues))

    def test_augmented_assign_not_flagged(self):
        code = "def f():\n    x = 0\n    x += 1\n    return x"
        p = CodeParser.from_string(code)
        issues = detect_unused_variables(p)
        self.assertFalse(any("'x'" in i.message for i in issues))


# ---------------------------------------------------------------------------
# Loop Analyzer tests
# ---------------------------------------------------------------------------

class TestLoopAnalyzer(unittest.TestCase):

    def test_detects_infinite_loop_no_break(self):
        code = "while True:\n    print('x')"
        p = CodeParser.from_string(code)
        issues = detect_loop_issues(p)
        categories = _categories(issues)
        self.assertIn("Infinite Loop", categories)

    def test_while_true_with_break_is_risky_not_infinite(self):
        code = "while True:\n    if True:\n        break"
        p = CodeParser.from_string(code)
        issues = detect_loop_issues(p)
        categories = _categories(issues)
        self.assertNotIn("Infinite Loop", categories)
        self.assertIn("Risky Loop", categories)

    def test_range_len_detected(self):
        code = "for i in range(len(data)):\n    print(data[i])"
        p = CodeParser.from_string(code)
        issues = detect_loop_issues(p)
        self.assertTrue(any(i.category == "Inefficient Loop" for i in issues))

    def test_string_concat_in_loop(self):
        code = 's = ""\nfor x in items:\n    s += " "'
        p = CodeParser.from_string(code)
        issues = detect_loop_issues(p)
        self.assertTrue(any(i.category == "Inefficient String Building" for i in issues))

    def test_mutation_during_iteration(self):
        code = "for x in lst:\n    lst.remove(x)"
        p = CodeParser.from_string(code)
        issues = detect_loop_issues(p)
        self.assertTrue(any(i.category == "Mutation During Iteration" for i in issues))


# ---------------------------------------------------------------------------
# Dead Code tests
# ---------------------------------------------------------------------------

class TestDeadCode(unittest.TestCase):

    def test_unreachable_after_return(self):
        code = "def f():\n    return 1\n    x = 2"
        p = CodeParser.from_string(code)
        issues = detect_dead_code(p)
        self.assertTrue(any(i.category == "Dead Code" for i in issues))

    def test_if_false_flagged(self):
        code = "if False:\n    print('dead')"
        p = CodeParser.from_string(code)
        issues = detect_dead_code(p)
        self.assertTrue(any("False" in i.message for i in issues))

    def test_unused_import(self):
        code = "import json\nx = 1"
        p = CodeParser.from_string(code)
        issues = detect_dead_code(p)
        self.assertTrue(any(i.category == "Unused Import" for i in issues))

    def test_used_import_not_flagged(self):
        code = "import os\nprint(os.getcwd())"
        p = CodeParser.from_string(code)
        issues = detect_dead_code(p)
        self.assertFalse(any("'os'" in i.message for i in issues))

    def test_unused_function_flagged(self):
        code = "def helper(): return 1\ndef main(): return 2\nmain()"
        p = CodeParser.from_string(code)
        issues = detect_dead_code(p)
        self.assertTrue(any(
            i.category == "Unused Function" and "helper" in i.message
            for i in issues
        ))


# ---------------------------------------------------------------------------
# Optimizations tests
# ---------------------------------------------------------------------------

class TestOptimizations(unittest.TestCase):

    def test_bare_except_flagged(self):
        code = "try:\n    pass\nexcept:\n    pass"
        p = CodeParser.from_string(code)
        issues = detect_optimizations(p)
        self.assertTrue(any(i.category == "Bad Practice" for i in issues))

    def test_specific_except_not_flagged(self):
        code = "try:\n    pass\nexcept ValueError:\n    pass"
        p = CodeParser.from_string(code)
        issues = detect_optimizations(p)
        self.assertFalse(any(i.category == "Bad Practice" for i in issues))

    def test_open_without_context(self):
        code = "f = open('x.txt')\nf.read()"
        p = CodeParser.from_string(code)
        issues = detect_optimizations(p)
        self.assertTrue(any(i.category == "Resource Leak" for i in issues))

    def test_open_with_context_not_flagged(self):
        code = "with open('x.txt') as f:\n    f.read()"
        p = CodeParser.from_string(code)
        issues = detect_optimizations(p)
        self.assertFalse(any(i.category == "Resource Leak" for i in issues))

    def test_redundant_bool_compare(self):
        code = "if x == True:\n    pass"
        p = CodeParser.from_string(code)
        issues = detect_optimizations(p)
        self.assertTrue(any(i.category == "Redundant Comparison" for i in issues))

    def test_list_membership_flagged(self):
        code = "if x in [1, 2, 3, 4, 5]:\n    pass"
        p = CodeParser.from_string(code)
        issues = detect_optimizations(p)
        self.assertTrue(any(i.category == "Optimization" for i in issues))

    def test_append_loop_flagged(self):
        code = "result = []\nfor x in data:\n    result.append(x * 2)"
        p = CodeParser.from_string(code)
        issues = detect_optimizations(p)
        self.assertTrue(any(i.category == "Optimization" for i in issues))


# ---------------------------------------------------------------------------
# Code Smells tests
# ---------------------------------------------------------------------------

class TestCodeSmells(unittest.TestCase):

    def test_long_function_flagged(self):
        body = "    x = 1\n" * 60
        code = f"def big_func():\n{body}    return x"
        p = CodeParser.from_string(code)
        issues = detect_code_smells(p)
        self.assertTrue(any(i.category == "Long Function" for i in issues))

    def test_too_many_params(self):
        code = "def f(a, b, c, d, e, f, g): pass"
        p = CodeParser.from_string(code)
        issues = detect_code_smells(p)
        self.assertTrue(any(i.category == "Too Many Parameters" for i in issues))

    def test_missing_docstring(self):
        code = "def public_func():\n    return 1"
        p = CodeParser.from_string(code)
        issues = detect_code_smells(p)
        self.assertTrue(any(i.category == "Missing Docstring" for i in issues))

    def test_docstring_present_not_flagged(self):
        code = 'def public_func():\n    """Does something."""\n    return 1'
        p = CodeParser.from_string(code)
        issues = detect_code_smells(p)
        self.assertFalse(any(
            i.category == "Missing Docstring" and "public_func" in i.message
            for i in issues
        ))

    def test_magic_number(self):
        code = "def calc(x):\n    return x * 86400"
        p = CodeParser.from_string(code)
        issues = detect_code_smells(p)
        self.assertTrue(any(i.category == "Magic Number" for i in issues))


# ---------------------------------------------------------------------------
# Complexity tests
# ---------------------------------------------------------------------------

class TestComplexity(unittest.TestCase):

    def test_no_loops_is_O1(self):
        code = "def add(a, b):\n    return a + b"
        p = CodeParser.from_string(code)
        cmap, _ = estimate_complexity(p)
        self.assertEqual(cmap.get("add"), "O(1)")

    def test_single_loop_is_On(self):
        code = "def total(lst):\n    s = 0\n    for x in lst:\n        s += x\n    return s"
        p = CodeParser.from_string(code)
        cmap, _ = estimate_complexity(p)
        self.assertEqual(cmap.get("total"), "O(n)")

    def test_nested_loops_is_On2(self):
        code = "def pairs(a):\n    for i in a:\n        for j in a:\n            pass"
        p = CodeParser.from_string(code)
        cmap, _ = estimate_complexity(p)
        self.assertEqual(cmap.get("pairs"), "O(n²)")

    def test_high_complexity_generates_issue(self):
        code = "def pairs(a):\n    for i in a:\n        for j in a:\n            pass"
        p = CodeParser.from_string(code)
        _, issues = estimate_complexity(p)
        self.assertTrue(len(issues) > 0)


# ---------------------------------------------------------------------------
# Scorer tests
# ---------------------------------------------------------------------------

class TestScorer(unittest.TestCase):

    def test_perfect_score_no_issues(self):
        from analyzer.ast_parser import AnalysisResult
        result = AnalysisResult()
        result.metrics = {"docstring_coverage": 1.0, "max_function_lines": 10}
        compute_score(result)
        self.assertGreaterEqual(result.score, 90)

    def test_high_issues_reduce_score(self):
        from analyzer.ast_parser import AnalysisResult
        result = AnalysisResult()
        result.metrics = {}
        for _ in range(5):
            result.add_issue(Issue(
                category="Test", message="x", line=1,
                severity="High", suggestion="y"
            ))
        compute_score(result)
        self.assertLess(result.score, 70)


# ---------------------------------------------------------------------------
# End-to-end engine tests
# ---------------------------------------------------------------------------

class TestEngine(unittest.TestCase):

    def test_analyze_clean_code(self):
        code = '''"""Clean module."""\n\ndef add(a: int, b: int) -> int:\n    """Add two numbers."""\n    return a + b\n\nresult = add(1, 2)\n'''
        result = analyze_code(code)
        # Clean code should score reasonably well
        self.assertGreater(result.score, 50)

    def test_analyze_buggy_file(self):
        buggy_path = os.path.join(os.path.dirname(__file__), "sample_buggy.py")
        if os.path.exists(buggy_path):
            result = analyze_code(open(buggy_path).read(), filename=buggy_path)
            # Must detect many issues
            self.assertGreater(result.total_issues, 5)
            # Score should be low
            self.assertLess(result.score, 75)

    def test_syntax_error_raises_value_error(self):
        with self.assertRaises(ValueError):
            analyze_code("def broken(:")

    def test_result_has_all_fields(self):
        result = analyze_code("x = 1\n")
        self.assertIsNotNone(result.score)
        self.assertIsInstance(result.issues, list)
        self.assertIsInstance(result.metrics, dict)
        self.assertIsInstance(result.complexity_info, dict)


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    loader = unittest.TestLoader()
    suite  = loader.loadTestsFromModule(sys.modules[__name__])
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)

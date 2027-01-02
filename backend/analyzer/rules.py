"""Built-in static analyzer rules for DevFabric."""

from __future__ import annotations

import ast
import re

from backend.analyzer.registry import AnalysisContext, AnalyzerRule, Finding, RuleRegistry

_LOOSE_EQUALITY_RE = re.compile(r"(?<![=!])==(?!=)")


def _check_python_syntax_error(ctx: AnalysisContext, rule: AnalyzerRule) -> list[Finding]:
    if ctx.syntax_error is None:
        return []
    return [
        rule.finding(
            message=f"SyntaxError: {ctx.syntax_error.msg}",
            line=ctx.syntax_error.lineno,
        )
    ]


def _check_python_bare_except(ctx: AnalysisContext, rule: AnalyzerRule) -> list[Finding]:
    if ctx.tree is None:
        return []
    findings: list[Finding] = []
    for node in ast.walk(ctx.tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            findings.append(
                rule.finding(
                    message="Bare `except:` clause catches system exits and keyboard interrupts.",
                    line=node.lineno,
                )
            )
    return findings


def _check_python_silent_except(ctx: AnalysisContext, rule: AnalyzerRule) -> list[Finding]:
    if ctx.tree is None:
        return []
    findings: list[Finding] = []
    for node in ast.walk(ctx.tree):
        if (
            isinstance(node, ast.ExceptHandler)
            and len(node.body) == 1
            and isinstance(node.body[0], ast.Pass)
        ):
            findings.append(
                rule.finding(
                    message="Exception handler silently ignores errors with `pass`.",
                    line=node.lineno,
                )
            )
    return findings


def _check_python_mutable_default_arg(ctx: AnalysisContext, rule: AnalyzerRule) -> list[Finding]:
    if ctx.tree is None:
        return []
    findings: list[Finding] = []
    for node in ast.walk(ctx.tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for default in [*node.args.defaults, *node.args.kw_defaults]:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    findings.append(
                        rule.finding(
                            message=f"Mutable default argument in function `{node.name}`.",
                            line=node.lineno,
                        )
                    )
    return findings


def _check_python_dangerous_eval_exec(ctx: AnalysisContext, rule: AnalyzerRule) -> list[Finding]:
    if ctx.tree is None:
        return []
    findings: list[Finding] = []
    for node in ast.walk(ctx.tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"eval", "exec"}
        ):
            findings.append(
                rule.finding(
                    message=f"Use of `{node.func.id}()` can execute arbitrary code.",
                    line=node.lineno,
                )
            )
    return findings


def _check_python_print_call(ctx: AnalysisContext, rule: AnalyzerRule) -> list[Finding]:
    if ctx.tree is None or "logging" in ctx.code:
        return []
    findings: list[Finding] = []
    for node in ast.walk(ctx.tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
            findings.append(
                rule.finding(
                    message="Found `print()` call in source code.",
                    line=node.lineno,
                )
            )
    return findings


def _check_python_none_comparison(ctx: AnalysisContext, rule: AnalyzerRule) -> list[Finding]:
    if ctx.tree is None:
        return []
    findings: list[Finding] = []
    for node in ast.walk(ctx.tree):
        if isinstance(node, ast.Compare):
            for op, comparator in zip(node.ops, node.comparators):
                if (
                    isinstance(op, (ast.Eq, ast.NotEq))
                    and isinstance(comparator, ast.Constant)
                    and comparator.value is None
                ):
                    findings.append(
                        rule.finding(
                            message="Comparing directly with `None` using `==` or `!=`.",
                            line=node.lineno,
                        )
                    )
    return findings


def _check_generic_loose_equality(ctx: AnalysisContext, rule: AnalyzerRule) -> list[Finding]:
    findings: list[Finding] = []
    for idx, line in enumerate(ctx.lines, start=1):
        if _LOOSE_EQUALITY_RE.search(line):
            findings.append(
                rule.finding(
                    message="Loose equality `==` can cause unexpected type coercion.",
                    line=idx,
                )
            )
    return findings


def _check_generic_eval_call(ctx: AnalysisContext, rule: AnalyzerRule) -> list[Finding]:
    findings: list[Finding] = []
    for idx, line in enumerate(ctx.lines, start=1):
        if "eval(" in line:
            findings.append(
                rule.finding(
                    message="Use of `eval()` introduces security risks.",
                    line=idx,
                )
            )
    return findings


def _check_generic_console_log(ctx: AnalysisContext, rule: AnalyzerRule) -> list[Finding]:
    findings: list[Finding] = []
    for idx, line in enumerate(ctx.lines, start=1):
        if "console.log(" in line:
            findings.append(
                rule.finding(
                    message="Found `console.log()` statement.",
                    line=idx,
                )
            )
    return findings


BUILTIN_RULES: tuple[AnalyzerRule, ...] = (
    AnalyzerRule(
        rule_id="python.syntax-error",
        name="Python Syntax Error",
        description="Detects Python syntax errors when parsing the submitted source code.",
        languages=frozenset({"python"}),
        severity="error",
        default_suggestion="Check punctuation, matching brackets, colons, and indentation near this line.",
        check=_check_python_syntax_error,
    ),
    AnalyzerRule(
        rule_id="python.bare-except",
        name="Bare Except Clause",
        description="Flags bare `except:` blocks that catch SystemExit and KeyboardInterrupt.",
        languages=frozenset({"python"}),
        severity="warning",
        default_suggestion="Catch a specific exception type (e.g., `except ValueError:`).",
        check=_check_python_bare_except,
    ),
    AnalyzerRule(
        rule_id="python.silent-except",
        name="Silent Exception Handler",
        description="Flags exception handlers whose body is only `pass`.",
        languages=frozenset({"python"}),
        severity="warning",
        default_suggestion="Log the error or handle it explicitly instead of swallowing it.",
        check=_check_python_silent_except,
    ),
    AnalyzerRule(
        rule_id="python.mutable-default-arg",
        name="Mutable Default Argument",
        description="Flags list, dict, or set literals used as function default arguments.",
        languages=frozenset({"python"}),
        severity="warning",
        default_suggestion="Default to `None` and initialize the container inside the function body.",
        check=_check_python_mutable_default_arg,
    ),
    AnalyzerRule(
        rule_id="python.dangerous-eval-exec",
        name="Dynamic Code Execution",
        description="Flags calls to `eval()` or `exec()` in Python code.",
        languages=frozenset({"python"}),
        severity="error",
        default_suggestion="Replace with safe parsing (e.g., `ast.literal_eval()` or explicit mapping).",
        check=_check_python_dangerous_eval_exec,
    ),
    AnalyzerRule(
        rule_id="python.print-call",
        name="Print Call",
        description="Flags `print()` calls when `logging` is not used in the snippet.",
        languages=frozenset({"python"}),
        severity="info",
        default_suggestion="Consider using the `logging` module for configurable log levels.",
        check=_check_python_print_call,
    ),
    AnalyzerRule(
        rule_id="python.none-comparison",
        name="Equality Comparison With None",
        description="Flags `== None` and `!= None` comparisons in Python code.",
        languages=frozenset({"python"}),
        severity="info",
        default_suggestion="Use `is None` or `is not None` (PEP 8).",
        check=_check_python_none_comparison,
    ),
    AnalyzerRule(
        rule_id="generic.loose-equality",
        name="Loose Equality Operator",
        description="Flags `==` in non-Python languages where `===` is safer.",
        languages=frozenset({"*"}),
        excluded_languages=frozenset({"python"}),
        severity="warning",
        default_suggestion="Prefer strict equality `===`.",
        check=_check_generic_loose_equality,
    ),
    AnalyzerRule(
        rule_id="generic.eval-call",
        name="Dynamic eval() Call",
        description="Flags `eval(` calls in non-Python languages.",
        languages=frozenset({"*"}),
        excluded_languages=frozenset({"python"}),
        severity="error",
        default_suggestion="Avoid dynamic code evaluation; use safe parsers or lookup tables.",
        check=_check_generic_eval_call,
    ),
    AnalyzerRule(
        rule_id="generic.console-log",
        name="Console Log Statement",
        description="Flags `console.log(` calls in non-Python languages.",
        languages=frozenset({"*"}),
        excluded_languages=frozenset({"python"}),
        severity="info",
        default_suggestion="Remove debug logging before committing or use a logger.",
        check=_check_generic_console_log,
    ),
)


def create_default_registry() -> RuleRegistry:
    """Create a new ``RuleRegistry`` populated with all built-in rules."""
    return RuleRegistry(BUILTIN_RULES)


default_registry = create_default_registry()

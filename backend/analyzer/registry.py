"""Typed, extensible registry for DevFabric local static analyzer rules."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Callable, Iterable, Literal, Optional, Sequence

Severity = Literal["info", "warning", "error"]
VALID_SEVERITIES: frozenset[str] = frozenset({"info", "warning", "error"})


@dataclass(frozen=True)
class Finding:
    """Structured finding produced by an analyzer rule."""

    rule_id: str
    severity: Severity
    message: str
    line: Optional[int] = None
    suggestion: str = ""


@dataclass(frozen=True)
class AnalysisContext:
    """Normalized input and pre-parsed artifacts shared across rules."""

    code: str
    language: str
    lines: tuple[str, ...]
    query: str = ""
    context: str = ""
    tree: Optional[ast.AST] = None
    syntax_error: Optional[SyntaxError] = None

    @classmethod
    def from_code(
        cls,
        code: str,
        language: str = "python",
        *,
        query: str = "",
        context: str = "",
    ) -> AnalysisContext:
        """Build an ``AnalysisContext``, parsing Python AST once when applicable."""
        normalized_language = language.strip().lower() or "python"
        lines = tuple(code.splitlines())
        tree: Optional[ast.AST] = None
        syntax_error: Optional[SyntaxError] = None

        if normalized_language == "python":
            try:
                tree = ast.parse(code)
            except SyntaxError as exc:
                syntax_error = exc

        return cls(
            code=code,
            language=normalized_language,
            lines=lines,
            query=query,
            context=context,
            tree=tree,
            syntax_error=syntax_error,
        )


RuleCheck = Callable[[AnalysisContext, "AnalyzerRule"], Sequence[Finding]]


@dataclass(frozen=True)
class AnalyzerRule:
    """Definition of a single static analyzer rule."""

    rule_id: str
    name: str
    description: str
    languages: frozenset[str]
    severity: Severity
    check: RuleCheck
    default_suggestion: str = ""
    excluded_languages: frozenset[str] = field(default_factory=frozenset)
    enabled_by_default: bool = True

    def __post_init__(self) -> None:
        if not self.rule_id or not self.rule_id.strip():
            raise ValueError("rule_id must be a non-empty string.")
        if self.severity not in VALID_SEVERITIES:
            raise ValueError(f"Unsupported severity {self.severity!r}; expected one of {sorted(VALID_SEVERITIES)}.")
        if not self.languages:
            raise ValueError(f"Rule {self.rule_id!r} must specify at least one language or '*'.")
        object.__setattr__(
            self,
            "languages",
            frozenset(lang.strip().lower() for lang in self.languages if lang.strip()),
        )
        object.__setattr__(
            self,
            "excluded_languages",
            frozenset(lang.strip().lower() for lang in self.excluded_languages if lang.strip()),
        )

    def applies_to(self, language: str) -> bool:
        """Return True if this rule should run for ``language``."""
        normalized = language.strip().lower()
        if normalized in self.excluded_languages:
            return False
        return "*" in self.languages or normalized in self.languages

    def finding(
        self,
        message: str,
        *,
        line: Optional[int] = None,
        suggestion: Optional[str] = None,
        severity: Optional[Severity] = None,
    ) -> Finding:
        """Construct a ``Finding`` bound to this rule's ID and defaults."""
        return Finding(
            rule_id=self.rule_id,
            severity=severity or self.severity,
            message=message,
            line=line,
            suggestion=self.default_suggestion if suggestion is None else suggestion,
        )


class RuleRegistry:
    """Ordered, typed registry for registering, composing, and running rules."""

    def __init__(self, rules: Iterable[AnalyzerRule] = ()) -> None:
        self._rules: dict[str, AnalyzerRule] = {}
        for rule in rules:
            self.register(rule)

    def register(self, rule: AnalyzerRule, *, replace: bool = False) -> AnalyzerRule:
        """Register an ``AnalyzerRule`` by its stable ``rule_id``."""
        if rule.rule_id in self._rules and not replace:
            raise ValueError(f"Rule {rule.rule_id!r} is already registered.")
        self._rules[rule.rule_id] = rule
        return rule

    def unregister(self, rule_id: str) -> Optional[AnalyzerRule]:
        """Remove and return a rule by ``rule_id``, or ``None`` if absent."""
        return self._rules.pop(rule_id, None)

    def get(self, rule_id: str) -> Optional[AnalyzerRule]:
        """Return a registered rule by ``rule_id``, or ``None`` if absent."""
        return self._rules.get(rule_id)

    def list_rules(
        self,
        *,
        language: Optional[str] = None,
        include_disabled: bool = False,
    ) -> list[AnalyzerRule]:
        """List registered rules, optionally filtered by language and enabled state."""
        rules = list(self._rules.values())
        if not include_disabled:
            rules = [rule for rule in rules if rule.enabled_by_default]
        if language is not None:
            rules = [rule for rule in rules if rule.applies_to(language)]
        return rules

    def compose(
        self,
        *,
        rule_ids: Optional[Iterable[str]] = None,
        exclude_rule_ids: Optional[Iterable[str]] = None,
        language: Optional[str] = None,
        include_disabled: bool = False,
    ) -> RuleRegistry:
        """Create a new ``RuleRegistry`` containing a selected subset of rules."""
        include_set = set(rule_ids) if rule_ids is not None else None
        if include_set is not None:
            unknown = sorted(rid for rid in include_set if rid not in self._rules)
            if unknown:
                raise KeyError(f"Unknown rule_id(s): {', '.join(unknown)}")

        exclude_set = set(exclude_rule_ids) if exclude_rule_ids is not None else set()
        selected: list[AnalyzerRule] = []
        for rule in self._rules.values():
            if include_set is not None:
                if rule.rule_id not in include_set:
                    continue
            elif not include_disabled and not rule.enabled_by_default:
                continue

            if rule.rule_id in exclude_set:
                continue
            if language is not None and not rule.applies_to(language):
                continue
            selected.append(rule)

        return RuleRegistry(selected)

    def run(
        self,
        code: str,
        language: str = "python",
        *,
        query: str = "",
        context: str = "",
        rule_ids: Optional[Iterable[str]] = None,
        exclude_rule_ids: Optional[Iterable[str]] = None,
    ) -> list[Finding]:
        """Execute applicable rules against ``code`` and return all findings."""
        active = (
            self.compose(
                rule_ids=rule_ids,
                exclude_rule_ids=exclude_rule_ids,
                language=language,
            )
            if (rule_ids is not None or exclude_rule_ids is not None)
            else self
        )
        ctx = AnalysisContext.from_code(
            code,
            language=language,
            query=query,
            context=context,
        )
        findings: list[Finding] = []
        for rule in active.list_rules(language=ctx.language, include_disabled=(rule_ids is not None)):
            findings.extend(rule.check(ctx, rule))
        return findings

    def __len__(self) -> int:
        return len(self._rules)

    def __contains__(self, rule_id: str) -> bool:
        return rule_id in self._rules

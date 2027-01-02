"""Dependency-free JavaScript/TypeScript lexer and structure scanner.

This module gives the local analyzer a small, self-contained tokenizer for
JavaScript and TypeScript plus a lightweight structure scanner built on top of
it. It lets DevFabric reason about real syntax (modules, classes, functions,
async code) instead of matching arbitrary source text, and makes sure strings,
comments, template literals, and regular-expression literals are never mistaken
for code patterns.

Supported syntax (best effort, dependency-free)
-----------------------------------------------
* Line (``//``) and block (``/* */``) comments.
* Single/double-quoted strings with backslash escapes and line continuations.
* Template literals with arbitrarily nested ``${ ... }`` interpolation.
* Regular-expression literals with character classes and flags, disambiguated
  from division using the preceding significant token.
* Numbers: decimal, hexadecimal, binary, octal, exponents, separators (``_``),
  and BigInt (``n``) suffixes.
* Identifiers/keywords and the common punctuator/operator set.
* Structure: ``import``/``export`` statements, ``class`` bodies and their
  methods (including TypeScript modifiers, generics, and ``#private`` members),
  ``function`` declarations/expressions, and arrow functions assigned to
  variables, with async detection.

Parser-failure behavior
-----------------------
Tokenizing never raises on malformed input: an unterminated string, template,
regex, or block comment is emitted as a single token that runs to the end of the
input. :func:`analyze_structure` additionally reports bracket-balance problems
(unmatched or unclosed ``()``/``[]``/``{}``) as :class:`ParseError` entries and
sets :attr:`StructureResult.ok` to ``False`` while still returning the structure
it could recover. Callers therefore always receive a best-effort result plus
explicit warnings instead of an exception.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

__all__ = [
    "Token",
    "ParseError",
    "ClassInfo",
    "FunctionInfo",
    "StructureResult",
    "tokenize",
    "mask_comments_and_strings",
    "analyze_structure",
]

KEYWORDS = frozenset(
    {
        "async", "await", "break", "case", "catch", "class", "const", "continue",
        "debugger", "default", "delete", "do", "else", "enum", "export", "extends",
        "false", "finally", "for", "function", "if", "import", "in", "instanceof",
        "let", "new", "null", "of", "return", "super", "switch", "this", "throw",
        "true", "try", "typeof", "var", "void", "while", "with", "yield",
        # TypeScript keywords / modifiers.
        "abstract", "as", "declare", "implements", "interface", "namespace",
        "private", "protected", "public", "readonly", "static", "type",
    }
)

# Keywords that terminate an expression, so a following ``/`` is division.
_EXPRESSION_ENDING_KEYWORDS = frozenset({"this", "super", "true", "false", "null"})

_OPENERS = {"(": ")", "[": "]", "{": "}"}
_CLOSERS = {")": "(", "]": "[", "}": "{"}

# Longest multi-character operators first so greedy matching is unambiguous.
_PUNCTUATORS = tuple(
    sorted(
        (
            ">>>=", "...", "===", "!==", "**=", "<<=", ">>=", ">>>", "&&=", "||=",
            "??=", "=>", "==", "!=", "<=", ">=", "&&", "||", "??", "?.", "++", "--",
            "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<", ">>", "**", "(",
            ")", "[", "]", "{", "}", ";", ",", "<", ">", "+", "-", "*", "/", "%",
            "&", "|", "^", "!", "~", "?", ":", "=", ".", "@", "#",
        ),
        key=len,
        reverse=True,
    )
)

# Keywords that can never be a method name even when followed by ``(``.
_NON_METHOD_KEYWORDS = frozenset(
    {
        "if", "for", "while", "switch", "catch", "return", "typeof", "do", "else",
        "new", "delete", "void", "in", "of", "case", "function", "class", "extends",
        "throw", "yield", "await", "as", "from", "export", "import", "default",
        "const", "let", "var", "this", "super", "instanceof", "try", "finally",
        "break", "continue", "true", "false", "null", "static", "async", "abstract",
        "type", "interface", "enum", "namespace", "declare", "implements",
        "public", "private", "protected", "readonly", "with", "debugger",
    }
)

# Contexts that can immediately precede a class member definition (a method
# name or a field name). Restricting to these prevents expressions such as
# ``new Map<string, string>()`` from being mistaken for methods.
_MEMBER_PRECEDING_PUNCTUATORS = frozenset({"{", "}", ";", "#", "*"})
_MEMBER_PRECEDING_KEYWORDS = frozenset(
    {"public", "private", "protected", "static", "async", "readonly", "abstract", "declare", "override"}
)
_MEMBER_PRECEDING_IDENTIFIERS = frozenset({"get", "set"})

_DECLARATION_KEYWORDS = frozenset({"function", "class", "const", "let", "var"})


@dataclass(frozen=True)
class Token:
    """A single lexical token spanning ``code[start:end]``."""

    kind: str  # "keyword" | "identifier" | "number" | "string" | "template"
    #            "regex" | "punctuator" | "comment"
    value: str
    start: int
    end: int
    line: int


@dataclass(frozen=True)
class ParseError:
    """A recoverable syntax problem (unbalanced brackets, etc.)."""

    message: str
    line: int


@dataclass
class ClassInfo:
    """A class declaration recovered from the token stream."""

    name: str
    line: int
    methods: list[str] = field(default_factory=list)
    is_exported: bool = False
    is_abstract: bool = False


@dataclass
class FunctionInfo:
    """A named function, function expression, or arrow function."""

    name: str
    line: int
    is_async: bool = False
    kind: str = "function"  # "function" | "arrow"


@dataclass
class StructureResult:
    """Parser-backed summary of a JavaScript/TypeScript snippet."""

    imports: list[str] = field(default_factory=list)
    exports: list[str] = field(default_factory=list)
    classes: list[ClassInfo] = field(default_factory=list)
    functions: list[FunctionInfo] = field(default_factory=list)
    has_async: bool = False
    errors: list[ParseError] = field(default_factory=list)
    ok: bool = True


def _scan_number(code: str, i: int) -> int:
    """Return the end index of a numeric literal starting at ``i``."""
    n = len(code)
    j = i
    if code[j] == "0" and j + 1 < n and code[j + 1] in "xXbBoO":
        j += 2
        while j < n and (code[j].isalnum() or code[j] == "_"):
            j += 1
        return j
    while j < n and (code[j].isdigit() or code[j] == "_"):
        j += 1
    if j < n and code[j] == ".":
        j += 1
        while j < n and (code[j].isdigit() or code[j] == "_"):
            j += 1
    if j < n and code[j] in "eE":
        k = j + 1
        if k < n and code[k] in "+-":
            k += 1
        if k < n and code[k].isdigit():
            j = k
            while j < n and (code[j].isdigit() or code[j] == "_"):
                j += 1
    if j < n and code[j] == "n":  # BigInt suffix.
        j += 1
    return j


def _scan_regex(code: str, i: int) -> Optional[int]:
    """Return the end index of a regex literal at ``i`` (``/``), else ``None``."""
    n = len(code)
    j = i + 1
    in_class = False
    while j < n:
        c = code[j]
        if c == "\\":
            j += 2
            continue
        if c == "\n":
            return None  # Regex literals cannot span lines.
        if c == "[":
            in_class = True
        elif c == "]":
            in_class = False
        elif c == "/" and not in_class:
            j += 1
            while j < n and code[j].isalpha():
                j += 1
            return j
        j += 1
    return None


def _regex_allowed(prev: Optional[Token]) -> bool:
    """Return whether a ``/`` after ``prev`` begins a regex literal."""
    if prev is None:
        return True
    if prev.kind in ("number", "string", "template", "regex", "identifier"):
        return False
    if prev.kind == "keyword":
        return prev.value not in _EXPRESSION_ENDING_KEYWORDS
    return prev.value not in (")", "]", "}")


def tokenize(code: str) -> list[Token]:
    """Tokenize JavaScript/TypeScript source.

    Whitespace is skipped. Comments are emitted as ``comment`` tokens so callers
    can mask or ignore them. Unterminated literals are emitted as a single token
    running to the end of the input; this function never raises.
    """
    tokens: list[Token] = []
    n = len(code)
    i = 0
    line = 1
    prev: Optional[Token] = None

    def push(kind: str, start: int, end: int, value: str, line_no: int) -> None:
        nonlocal prev
        token = Token(kind=kind, value=value, start=start, end=end, line=line_no)
        tokens.append(token)
        if kind != "comment":
            prev = token

    while i < n:
        ch = code[i]

        if ch in " \t\r\f\v\u00a0\ufeff":
            i += 1
            continue
        if ch == "\n":
            line += 1
            i += 1
            continue

        # Comments.
        if ch == "/" and code.startswith("//", i):
            start = i
            i += 2
            while i < n and code[i] != "\n":
                i += 1
            push("comment", start, i, code[start:i], line)
            continue
        if ch == "/" and code.startswith("/*", i):
            start = i
            start_line = line
            i += 2
            while i < n and not code.startswith("*/", i):
                if code[i] == "\n":
                    line += 1
                i += 1
            i = min(i + 2, n)
            push("comment", start, i, code[start:i], start_line)
            continue

        # Quoted strings.
        if ch in ("'", '"'):
            start = i
            start_line = line
            quote = ch
            i += 1
            while i < n:
                c = code[i]
                if c == "\\":
                    if i + 1 < n:
                        if code[i + 1] == "\n":
                            line += 1
                        i += 2
                    else:
                        i += 1
                    continue
                if c == "\n":
                    break  # Unterminated string literal.
                i += 1
                if c == quote:
                    break
            push("string", start, i, code[start:i], start_line)
            continue

        # Template literals.
        if ch == "`":
            start = i
            start_line = line
            i += 1
            while i < n:
                c = code[i]
                if c == "\\":
                    if i + 1 < n:
                        if code[i + 1] == "\n":
                            line += 1
                        i += 2
                    else:
                        i += 1
                    continue
                if c == "`":
                    i += 1
                    break
                if c == "$" and code.startswith("{", i + 1):
                    depth = 1
                    i += 2
                    while i < n and depth:
                        d = code[i]
                        if d == "\n":
                            line += 1
                        elif d == "{":
                            depth += 1
                        elif d == "}":
                            depth -= 1
                        i += 1
                    continue
                if c == "\n":
                    line += 1
                i += 1
            push("template", start, i, code[start:i], start_line)
            continue

        # Regular-expression literals (only when a regex may appear here).
        if ch == "/" and _regex_allowed(prev):
            end = _scan_regex(code, i)
            if end is not None:
                push("regex", i, end, code[i:end], line)
                i = end
                continue

        # Numbers.
        if ch.isdigit() or (ch == "." and i + 1 < n and code[i + 1].isdigit()):
            start = i
            i = _scan_number(code, i)
            push("number", start, i, code[start:i], line)
            continue

        # Identifiers and keywords (Unicode letters are accepted).
        if ch.isalpha() or ch in "_$" or ord(ch) > 127:
            start = i
            i += 1
            while i < n and (code[i].isalnum() or code[i] in "_$" or ord(code[i]) > 127):
                i += 1
            value = code[start:i]
            push("keyword" if value in KEYWORDS else "identifier", start, i, value, line)
            continue

        # Punctuators/operators (fall back to a single unknown character).
        for punct in _PUNCTUATORS:
            if code.startswith(punct, i):
                push("punctuator", i, i + len(punct), punct, line)
                i += len(punct)
                break
        else:
            push("punctuator", i, i + 1, ch, line)
            i += 1

    return tokens


def mask_comments_and_strings(code: str) -> str:
    """Blank comments, strings, templates, and regex literals with spaces.

    The returned string has exactly the same length as ``code`` and preserves
    newlines, so character offsets and line numbers remain valid for the
    original source. This is the parser-backed replacement for the previous
    hand-rolled text masker.
    """
    chars = list(code)
    for token in tokenize(code):
        if token.kind in ("comment", "string", "template", "regex"):
            for k in range(token.start, token.end):
                if chars[k] != "\n":
                    chars[k] = " "
    return "".join(chars)


def _match_brackets(tokens: list[Token]) -> tuple[dict[int, int], list[ParseError]]:
    """Pair bracket token indices and collect balance errors."""
    pairs: dict[int, int] = {}
    errors: list[ParseError] = []
    stack: list[int] = []
    for idx, token in enumerate(tokens):
        if token.kind != "punctuator":
            continue
        if token.value in _OPENERS:
            stack.append(idx)
        elif token.value in _CLOSERS:
            if stack and tokens[stack[-1]].value == _CLOSERS[token.value]:
                pairs[stack.pop()] = idx
            else:
                errors.append(ParseError(f"Unmatched '{token.value}' at line {token.line}.", token.line))
    for idx in stack:
        opener = tokens[idx]
        errors.append(ParseError(f"Unclosed '{opener.value}' opened at line {opener.line}.", opener.line))
    return pairs, errors


def _has_modifier_before(tokens: list[Token], i: int, keyword: str) -> bool:
    """Return whether ``keyword`` appears within two tokens before index ``i``."""
    for offset in (1, 2):
        idx = i - offset
        if idx >= 0 and tokens[idx].kind == "keyword" and tokens[idx].value == keyword:
            return True
    return False


def _statement_end(code: str, tokens: list[Token], start: int) -> int:
    """Return the source offset where the statement starting at ``start`` ends."""
    depth = 0
    prev_line = tokens[start].line
    for token in tokens[start:]:
        if token.kind == "punctuator":
            if token.value in _OPENERS:
                depth += 1
            elif token.value in _CLOSERS:
                depth = max(0, depth - 1)
            elif token.value == ";" and depth == 0:
                return token.end
        if depth == 0 and token.line != prev_line:
            return token.start
        prev_line = token.line
    return len(code)


def _collect_imports(code: str, tokens: list[Token]) -> list[str]:
    """Collect normalized ``import`` statements (skipping dynamic ``import()``)."""
    imports: list[str] = []
    n = len(tokens)
    for idx, token in enumerate(tokens):
        if token.kind != "keyword" or token.value != "import":
            continue
        nxt = tokens[idx + 1] if idx + 1 < n else None
        if nxt is not None and nxt.kind == "punctuator" and nxt.value in ("(", "."):
            continue
        end = _statement_end(code, tokens, idx)
        text = " ".join(code[token.start:end].split()).rstrip(";").strip()
        if text and text not in imports:
            imports.append(text)
    return imports


def _collect_exports(tokens: list[Token]) -> list[str]:
    """Collect exported names (or ``default``/``*``) from ``export`` statements."""
    exports: list[str] = []
    n = len(tokens)
    for i, token in enumerate(tokens):
        if token.kind != "keyword" or token.value != "export":
            continue
        j = i + 1
        if j < n and tokens[j].kind == "keyword" and tokens[j].value == "default":
            exports.append("default")
            continue
        if j < n and tokens[j].kind == "punctuator" and tokens[j].value == "*":
            exports.append("*")
            continue
        if j < n and tokens[j].kind == "punctuator" and tokens[j].value == "{":
            k = j + 1
            while k < n and not (tokens[k].kind == "punctuator" and tokens[k].value == "}"):
                if tokens[k].kind == "identifier":
                    exports.append(tokens[k].value)
                k += 1
            continue
        while j < n and tokens[j].kind == "keyword" and (
            tokens[j].value == "async" or tokens[j].value in _DECLARATION_KEYWORDS
        ):
            j += 1
        if j < n and tokens[j].kind == "identifier":
            exports.append(tokens[j].value)
    return exports


def _precedes_member(prev: Token) -> bool:
    """Return whether ``prev`` is a valid lead-in for a class member definition."""
    if prev.kind == "punctuator":
        return prev.value in _MEMBER_PRECEDING_PUNCTUATORS
    if prev.kind == "keyword":
        return prev.value in _MEMBER_PRECEDING_KEYWORDS
    if prev.kind == "identifier":
        return prev.value in _MEMBER_PRECEDING_IDENTIFIERS
    return False


def _is_method_header(tokens: list[Token], i: int, limit: int, pairs: dict[int, int]) -> bool:
    """Return whether token ``i`` starts a method signature (generics, then ``(``)."""
    j = i + 1
    if j < limit and tokens[j].kind == "punctuator" and tokens[j].value == "<":
        depth = 0
        while j < limit:
            token = tokens[j]
            if token.kind == "punctuator":
                if token.value == "<":
                    depth += 1
                elif token.value == ">":
                    depth -= 1
                elif token.value == ">>":
                    depth -= 2
                elif token.value == ">>>":
                    depth -= 3
                elif token.value in (";", "{", "}"):
                    return False
            j += 1
            if depth <= 0:
                break
    if j >= limit or not (tokens[j].kind == "punctuator" and tokens[j].value == "("):
        return False
    close = pairs.get(j)
    if close is None or close + 1 >= limit:
        return False
    after = tokens[close + 1]
    return after.kind == "punctuator" and after.value in ("{", ":", ";")


def _collect_class_methods(
    tokens: list[Token], body_open: int, body_close: int, pairs: dict[int, int]
) -> list[str]:
    """Collect method names declared directly inside a class body."""
    methods: list[str] = []
    depth = 1
    i = body_open + 1
    while i < body_close:
        token = tokens[i]
        if token.kind == "punctuator" and token.value in _OPENERS:
            depth += 1
            i += 1
            continue
        if token.kind == "punctuator" and token.value in _CLOSERS:
            depth -= 1
            i += 1
            continue
        if (
            depth == 1
            and token.kind in ("identifier", "keyword")
            and token.value not in _NON_METHOD_KEYWORDS
            and token.value != "constructor"
            and _precedes_member(tokens[i - 1])
            and _is_method_header(tokens, i, body_close, pairs)
        ):
            methods.append(token.value)
        i += 1
    return methods


def _collect_classes(tokens: list[Token], pairs: dict[int, int]) -> list[ClassInfo]:
    """Collect class declarations and their method names."""
    classes: list[ClassInfo] = []
    n = len(tokens)
    for i, token in enumerate(tokens):
        if token.kind != "keyword" or token.value != "class":
            continue
        j = i + 1
        if j >= n or tokens[j].kind != "identifier":
            continue
        name = tokens[j].value
        body_open = None
        k = j + 1
        while k < n:
            candidate = tokens[k]
            if candidate.kind == "punctuator" and candidate.value == "{":
                body_open = k
                break
            if candidate.kind == "punctuator" and candidate.value == ";":
                break
            k += 1
        methods = (
            _collect_class_methods(tokens, body_open, pairs[body_open], pairs)
            if body_open is not None and body_open in pairs
            else []
        )
        classes.append(
            ClassInfo(
                name=name,
                line=token.line,
                methods=methods,
                is_exported=_has_modifier_before(tokens, i, "export"),
                is_abstract=_has_modifier_before(tokens, i, "abstract"),
            )
        )
    return classes


def _starts_with_function(tokens: list[Token], idx: int) -> bool:
    """Return whether a callable expression starts with the ``function`` keyword."""
    j = idx
    if j < len(tokens) and tokens[j].kind == "keyword" and tokens[j].value == "async":
        j += 1
    return j < len(tokens) and tokens[j].kind == "keyword" and tokens[j].value == "function"


def _is_callable_expression(tokens: list[Token], idx: int, pairs: dict[int, int]) -> bool:
    """Return whether the expression at ``idx`` is a function/arrow expression."""
    j = idx
    n = len(tokens)
    if j < n and tokens[j].kind == "keyword" and tokens[j].value == "async":
        j += 1
    if j >= n:
        return False
    token = tokens[j]
    if token.kind == "keyword" and token.value == "function":
        return True
    if token.kind == "punctuator" and token.value == "(":
        close = pairs.get(j)
        if close is None:
            return False
        after = close + 1
        return after < n and tokens[after].kind == "punctuator" and tokens[after].value == "=>"
    if token.kind == "identifier":
        after = j + 1
        return after < n and tokens[after].kind == "punctuator" and tokens[after].value == "=>"
    return False


def _collect_functions(tokens: list[Token], pairs: dict[int, int]) -> list[FunctionInfo]:
    """Collect named function declarations, expressions, and arrow functions."""
    functions: list[FunctionInfo] = []
    n = len(tokens)
    for i, token in enumerate(tokens):
        if token.kind == "keyword" and token.value == "function":
            is_async = i > 0 and tokens[i - 1].kind == "keyword" and tokens[i - 1].value == "async"
            j = i + 1
            if j < n and tokens[j].kind == "identifier":
                functions.append(FunctionInfo(name=tokens[j].value, line=token.line, is_async=is_async))
            continue
        if token.kind == "punctuator" and token.value == "=" and i > 0:
            prev = tokens[i - 1]
            if prev.kind == "identifier" and _is_callable_expression(tokens, i + 1, pairs):
                is_async = (
                    i + 1 < n and tokens[i + 1].kind == "keyword" and tokens[i + 1].value == "async"
                )
                kind = "function" if _starts_with_function(tokens, i + 1) else "arrow"
                functions.append(
                    FunctionInfo(name=prev.value, line=prev.line, is_async=is_async, kind=kind)
                )
    return functions


def analyze_structure(code: str) -> StructureResult:
    """Parse JS/TS source into a best-effort structure summary.

    Always returns a result; malformed input yields :class:`ParseError` entries
    in :attr:`StructureResult.errors` with :attr:`StructureResult.ok` set to
    ``False`` instead of raising.
    """
    tokens = tokenize(code)
    code_tokens = [token for token in tokens if token.kind != "comment"]
    pairs, errors = _match_brackets(code_tokens)
    return StructureResult(
        imports=_collect_imports(code, code_tokens),
        exports=_collect_exports(code_tokens),
        classes=_collect_classes(code_tokens, pairs),
        functions=_collect_functions(code_tokens, pairs),
        has_async=any(
            token.kind == "keyword" and token.value in ("async", "await") for token in code_tokens
        ),
        errors=errors,
        ok=not errors,
    )

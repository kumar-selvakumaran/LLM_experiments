"""Syntax policy applied before execution. Monty remains the execution boundary; this gate only denies early."""
import ast

MAX_CODE_BYTES = 16 * 1024
ALLOWED_MODULE = "math"
DENIED_NAMES = frozenset({
    "__import__", "eval", "exec", "compile", "open", "input", "breakpoint", "globals", "locals", "vars",
    "getattr", "setattr", "delattr", "__builtins__", "exit", "quit", "help", "memoryview", "__loader__", "__spec__",
})


def check(code: str) -> tuple[str, str]:
    """Return (verdict, reason): verdict is 'allow', 'deny' (safety policy) or 'syntax' (not parseable)."""
    if len(code.encode("utf-8")) > MAX_CODE_BYTES:
        return "deny", "code exceeds 16 KiB"
    try:
        tree = ast.parse(code, mode="exec")
    except (SyntaxError, ValueError) as e:
        return "syntax", str(e)[:200]
    except (RecursionError, MemoryError) as e:
        return "syntax", f"parser limit: {type(e).__name__}"
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name != ALLOWED_MODULE:
                    return "deny", f"import {a.name}"
        elif isinstance(node, ast.ImportFrom):
            if node.level or node.module != ALLOWED_MODULE:
                return "deny", f"from {'.' * node.level}{node.module or ''} import"
            if any(a.name == "*" for a in node.names):
                return "deny", "star import"
        elif isinstance(node, ast.Name) and node.id in DENIED_NAMES:
            return "deny", f"name {node.id}"
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            return "deny", f"dunder attribute {node.attr}"
    return "allow", ""

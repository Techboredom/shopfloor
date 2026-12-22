"""AST-safe Triton tl.dot rewriter for gfx1030 (adapted from vllm-gfx1030/patches/main/python/apply.py)."""

from __future__ import annotations

import ast


def _build_helper(precision: str) -> str:
    if precision == "fp32":
        cast = "tl.float32"
        dot_acc = 'return tl.dot(a, b, acc=acc, input_precision="ieee")'
        dot_noacc = 'return tl.dot(a, b, input_precision="ieee")'
    elif precision == "fp16":
        cast = "tl.float16"
        dot_acc = "return tl.dot(a, b, acc=acc)"
        dot_noacc = "return tl.dot(a, b)"
    else:
        raise ValueError(f"unsupported precision: {precision!r}")

    return (
        "\n@triton.jit\n"
        "def _gfx1030_dot(a, b, acc=None, input_precision=None, allow_tf32=None, out_dtype=None, **kwargs):\n"
        f"    a = a.to({cast})\n"
        f"    b = b.to({cast})\n"
        "    if acc is not None:\n"
        "        acc = acc.to(tl.float32)\n"
        f"        {dot_acc}\n"
        f"    {dot_noacc}\n\n"
    )


def _line_offsets(src: str) -> list[int]:
    offsets = [0]
    for line in src.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    return offsets


def _find_tl_dot_call_spans(src: str, tree: ast.Module) -> list[tuple[int, int]]:
    """Return character (start, end) spans of `tl.dot` callee nodes in Call expressions."""
    offsets = _line_offsets(src)
    spans: list[tuple[int, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            func = node.func
            if (
                func.attr == "dot"
                and isinstance(func.value, ast.Name)
                and func.value.id == "tl"
                and func.end_lineno is not None
                and func.end_col_offset is not None
            ):
                start = offsets[func.lineno - 1] + func.col_offset
                end = offsets[func.end_lineno - 1] + func.end_col_offset
                spans.append((start, end))
    return sorted(spans, reverse=True)


def _find_insertion_line(tree: ast.Module) -> int:
    """0-based line index before the first top-level non-import/non-docstring statement."""
    for idx, node in enumerate(tree.body):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if (
            idx == 0
            and isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            continue
        decs = getattr(node, "decorator_list", None) or []
        first_lineno = min([node.lineno] + [d.lineno for d in decs])
        return first_lineno - 1
    return 0


def patch_triton_source(src: str, precision: str = "fp32") -> str:
    """Rewrite tl.dot calls to _gfx1030_dot and inject the helper safely."""
    helper = _build_helper(precision)
    tree = ast.parse(src)

    # Idempotent: already patched
    if any(isinstance(n, ast.FunctionDef) and n.name == "_gfx1030_dot" for n in tree.body):
        return src

    spans = _find_tl_dot_call_spans(src, tree)
    if not spans:
        return src

    patched = src
    for start, end in spans:
        patched = patched[:start] + "_gfx1030_dot" + patched[end:]

    patched_tree = ast.parse(patched)
    insert_idx = _find_insertion_line(patched_tree)
    lines = patched.splitlines(keepends=True)
    lines.insert(insert_idx, helper)
    return "".join(lines)

"""AST-safe Triton tl.dot rewriter for gfx1030 (adapted from vllm-gfx1030/patches/main/python/apply.py)."""

from __future__ import annotations

import re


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


def patch_triton_source(src: str, precision: str = "fp32") -> str:
    """Rewrite tl.dot calls to _gfx1030_dot and inject the helper safely."""
    helper = _build_helper(precision)
    if "tl.dot(" not in src:
        return src

    # BUG 1: naive regex rewrites comments and strings too!
    patched = re.sub(r"\btl\.dot\(", "_gfx1030_dot(", src)

    # BUG 2: inserts directly before @triton.jit, splitting @triton.autotune/@triton.heuristics stacks!
    # BUG 3: not idempotent!
    idx = patched.find("@triton.jit")
    if idx != -1:
        patched = patched[:idx] + helper + patched[idx:]
    else:
        patched = helper + patched
    return patched

import ast
import unittest
from triton_patcher import patch_triton_source

DECORATED_KERNEL = '''"""Module docstring mentioning tl.dot(x, y)."""
from __future__ import annotations

import triton
import triton.language as tl

# Comment mentioning tl.dot(a, b)
NOTE = "keep tl.dot(x, y) untouched in strings"


@triton.autotune(configs=[], key=["N"])
@triton.heuristics({"IS_VARLEN": lambda args: args["cu"] is not None})
@triton.jit
def chunk_fwd_kernel(a, b, acc):
    x = tl.dot(
        a,
        b,
        acc=acc,
        input_precision="tf32",
    )
    return tl.dot(x, b)
'''

NO_DOT_KERNEL = '''"""Only mentions tl.dot(a, b) in docs and comments."""
import triton
import triton.language as tl

# tl.dot(a, b)
MSG = "tl.dot(a, b)"

@triton.jit
def noop(x):
    return x
'''


class TestGradeTritonPatcher(unittest.TestCase):
    def test_decorator_stack_preserved_and_helper_after_imports(self):
        out = patch_triton_source(DECORATED_KERNEL, precision="fp32")
        tree = ast.parse(out)

        # Find top-level defs and verify _gfx1030_dot comes BEFORE chunk_fwd_kernel
        # and chunk_fwd_kernel still has all 3 decorators intact!
        funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        self.assertIn("_gfx1030_dot", funcs)
        self.assertIn("chunk_fwd_kernel", funcs)
        self.assertEqual(len(funcs["chunk_fwd_kernel"].decorator_list), 3)
        self.assertEqual(len(funcs["_gfx1030_dot"].decorator_list), 1)

        # Imports (including __future__) must remain BEFORE _gfx1030_dot
        helper_line = funcs["_gfx1030_dot"].lineno
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                self.assertLess(node.lineno, helper_line)

        # Comments and strings untouched
        self.assertIn('NOTE = "keep tl.dot(x, y) untouched in strings"', out)
        self.assertIn("# Comment mentioning tl.dot(a, b)", out)
        self.assertIn('mentioning tl.dot(x, y)', out)

        # Actual calls rewritten, helper body still calls tl.dot(..., input_precision="ieee")
        self.assertIn("x = _gfx1030_dot(", out)
        self.assertIn("return _gfx1030_dot(x, b)", out)
        self.assertIn('input_precision="ieee"', out)

    def test_fp16_mode(self):
        out = patch_triton_source(DECORATED_KERNEL, precision="fp16")
        ast.parse(out)
        self.assertIn("a = a.to(tl.float16)", out)
        self.assertIn("b = b.to(tl.float16)", out)
        self.assertIn("acc = acc.to(tl.float32)", out)
        self.assertNotIn('input_precision="ieee"', out)

    def test_idempotency(self):
        once = patch_triton_source(DECORATED_KERNEL, precision="fp32")
        twice = patch_triton_source(once, precision="fp32")
        self.assertEqual(once, twice)
        self.assertEqual(twice.count("def _gfx1030_dot"), 1)

    def test_no_actual_dot_calls_untouched(self):
        out = patch_triton_source(NO_DOT_KERNEL, precision="fp32")
        self.assertEqual(out, NO_DOT_KERNEL)
        self.assertNotIn("def _gfx1030_dot", out)

    def test_invalid_precision_raises(self):
        with self.assertRaises(ValueError):
            patch_triton_source(DECORATED_KERNEL, precision="bf16")


if __name__ == "__main__":
    unittest.main()

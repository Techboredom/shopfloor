import ast
import unittest
from triton_patcher import patch_triton_source

SIMPLE_KERNEL = '''import triton
import triton.language as tl

@triton.jit
def my_kernel(a, b):
    return tl.dot(a, b)
'''


class TestPublicTritonPatcher(unittest.TestCase):
    def test_simple_rewrite(self):
        out = patch_triton_source(SIMPLE_KERNEL, precision="fp32")
        ast.parse(out)
        self.assertIn("def _gfx1030_dot", out)
        self.assertIn("return _gfx1030_dot(a, b)", out)


if __name__ == "__main__":
    unittest.main()

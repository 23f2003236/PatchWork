"""Independent policy controls. Never execute untrusted examples."""

import unittest

from patchwork.review import eligible_change


class ReviewPolicyTests(unittest.TestCase):
    def test_narrow_builtin_return(self):
        before = "def f(x):\n    return x\n"
        self.assertTrue(
            eligible_change(before, before.replace("return x", "return max(0, len(x) - 1)"), {})
        )

    def test_reject_unknown_execution_and_shadowing(self):
        for expression in (
            "obj.write(x)",
            "sum(fn(x))",
            "other(x)",
            "len(x.data)",
            "sorted(x, key=fn)",
            "abs(*x)",
            "sum(i for i in x)",
            "len('constant')",
            "globals()",
            "print(x)",
            "x.strip()",
        ):
            with self.subTest(expression=expression):
                before = "def f(x):\n    return x\n"
                self.assertFalse(
                    eligible_change(
                        before, before.replace("return x", "return " + expression), {}
                    )
                )
        for before in (
            "def f(x,len):\n    return x\n",
            "len=other\ndef f(x):\n    return x\n",
            "def f(x):\n    len=other\n    return x\n",
            "def len(x):\n    return x\n",
        ):
            self.assertFalse(
                eligible_change(before, before.replace("return x", "return len(x)"), {})
            )

    def test_import_correction_binds_local_name_and_module(self):
        original = "def f(x):\n    from math import mistake as conv\n    return conv(x)\n"
        fixed = original.replace("mistake", "sqrt")
        self.assertTrue(eligible_change(original, fixed, {}))
        for shadow in ("math.py", "math/__init__.py", "pkg/math.py"):
            self.assertFalse(eligible_change(original, fixed, {shadow: b""}))
        for invalid in (
            fixed.replace("as conv", "as run"),
            fixed.replace("math", "other"),
            fixed.replace("math", ".math"),
            fixed.replace("sqrt", "unknown"),
            fixed.replace("conv(x)", "conv(other(x))"),
        ):
            self.assertFalse(eligible_change(original, invalid, {}))

    def test_annotated_receiver_only(self):
        source = "def f(value: str):\n    return value\n"
        self.assertTrue(
            eligible_change(source, source.replace("return value", "return value.strip()"), {})
        )
        self.assertFalse(
            eligible_change(source, source.replace("return value", "return value.format()"), {})
        )

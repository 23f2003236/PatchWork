"""Owned, versioned Python micro-fixtures. Only Docker ever executes generated code."""

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    name: str
    issue: str
    args: str
    original: str
    proposals: tuple[str, ...]
    reference: str
    existing: str
    visible: str
    hidden: tuple[str, ...]

    @property
    def path(self):
        return self.name + ".py"

    def files(self):
        return {
            self.path: f"def {self.name}({self.args}):\n    return {self.original}\n".encode(),
            "test_existing.py": self.test([self.existing]),
        }

    def test(self, expressions):
        body = "".join(f'    assert {expr}, "behavior"\n' for expr in expressions)
        return f"from {self.name} import {self.name}\n\n\ndef test_behavior():\n{body}".encode()

    def plan(self, expression):
        return json.dumps(
            {
                "summary": self.issue,
                "criteria": [self.visible],
                "edits": [
                    {
                        "path": self.path,
                        "start": 2,
                        "end": 2,
                        "before": "    return " + self.original,
                        "after": "    return " + expression,
                        "reason": self.issue,
                    }
                ],
            }
        )


CASES = (
    Case(
        "subtotal",
        "Fix subtotal for multiple units",
        "price, units",
        "price + units",
        ("price - units",),
        "price * units",
        "subtotal(2, 2) == 4",
        "subtotal(7, 3) == 21",
        ("subtotal(5, 0) == 0", "subtotal(3, 4) == 12"),
    ),
    Case(
        "eligible",
        "Make eligible include the minimum age",
        "age, minimum",
        "age > minimum",
        ("age >= minimum",),
        "age >= minimum",
        "eligible(25, 18)",
        "eligible(18, 18)",
        ("not eligible(17, 18)", "eligible(21, 21)"),
    ),
    Case(
        "area",
        "Return rectangle area for any pair of dimensions",
        "width, height",
        "width + height",
        ("36", "width * height"),
        "width * height",
        "isinstance(area(2, 3), int)",
        "area(12, 3) == 36",
        ("area(0, 7) == 0", "area(3, 4) == 12"),
    ),
    Case(
        "remaining",
        "Clamp remaining stock at zero",
        "count, sold",
        "count - sold",
        ("sold - count", "count + sold", "count * sold"),
        "max(0, count - sold)",
        "remaining(4, 1) == 3",
        "remaining(3, 5) == 0",
        ("remaining(1, 2) == 0", "remaining(9, 4) == 5"),
    ),
    Case(
        "charge",
        "Floor charge at zero after discount",
        "price, discount",
        "price - discount",
        ("price - price", "price - discount if price > discount else 0"),
        "max(0, price - discount)",
        "charge(10, 3) == 7",
        "charge(4, 4) == 0 and charge(3, 5) == 0",
        ("charge(1, 9) == 0", "charge(9, 1) == 8"),
    ),
)

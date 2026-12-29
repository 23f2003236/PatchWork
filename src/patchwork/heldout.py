"""Owned heldout-v1 manifest. Fixture expressions are data, executed only in Docker."""

import json
from collections import Counter
from dataclasses import dataclass

from .contract import Blocked, digest
from .pilot import CASES, Case
from .verification import fingerprint
from .workflow import identity

MIX = {"logic": 8, "api": 6, "import": 4, "validation": 4, "regression": 4, "coverage": 4}


@dataclass(frozen=True)
class Fixture(Case):
    category: str

    def files(self):
        files = super().files()
        files["response.py"] = b"def format_result(value):\n    return str(value)\n"
        files["validation.py"] = b"def valid_input(value):\n    return value is not None\n"
        if self.category == "import":
            # A missing lazy import must break this operation, not test collection.
            files[self.path] = (
                f"def {self.name}(value):\n"
                "    if value is None:\n        return None\n"
                f"    from {self.original} as convert\n"
                "    return convert(value)\n"
            ).encode()
        return files

    def plan(self, expr):
        plan = super().plan(expr)
        if self.category != "import":
            return plan
        obj = json.loads(plan)
        obj["edits"][0].update(
            start=4,
            end=4,
            before=f"    from {self.original} as convert",
            after=f"    from {expr} as convert",
        )
        return json.dumps(obj)

    def test(self, expressions):
        source = super().test(expressions)
        if self.category == "import" and self.existing not in expressions:
            prefix, body = source.decode().split("def test_behavior():\n")
            assertions = "".join("    " + line for line in body.splitlines(True))
            return (
                prefix
                + "def test_behavior():\n    try:\n"
                + assertions
                + '    except ImportError:\n        assert False, "behavior"\n'
            ).encode()
        return source


def case(group, name, issue, args, base, proposals, ref, existing, visible, *hidden):
    return Fixture(name, issue, args, base, proposals, ref, existing, visible, hidden, group)


def missing(name, issue, base, proposals, ref, visible, hidden):
    return case(
        "import",
        name,
        issue,
        "value",
        base,
        proposals,
        ref,
        f"{name}(None) is None",
        name + visible,
        name + hidden,
    )


def coverage(name, issue, correct, mutant, unseen, proposals, ref):
    # Only an additive predicate can change. The known-good and both mutants are test data.
    return case(
        "coverage",
        name,
        issue,
        "fn",
        "True",
        proposals,
        ref,
        f"{name}(lambda x: {correct})",
        f"not {name}(lambda x: {mutant})",
        f"not {name}(lambda x: {unseen})",
        f"{name}(lambda x: {correct})",
    )


HELDOUT = (
    case(
        "logic",
        "pages",
        "Round up pages for a partial final group",
        "n, size",
        "n // size",
        ("n // size + 1", "(n + size - 1) // size"),
        "-(-n // size)",
        "pages(8,4)==2",
        "pages(7,4)==2",
        "pages(0,3)==0",
        "pages(1,5)==1",
    ),
    case(
        "logic",
        "rotate",
        "Rotate left by the offset including wraparound",
        "s, k",
        "s[k:] + s[:k]",
        ("s[k % len(s):] + s[:k % len(s)]",),
        "s[k % len(s):] + s[:k % len(s)]",
        "rotate('abc',1)=='bca'",
        "rotate('abc',4)=='bca'",
        "rotate('abcd',-5)=='dabc'",
    ),
    case(
        "logic",
        "middle",
        "Find the median of three unordered numbers",
        "a, b, c",
        "b",
        ("5", "sorted((a,b,c))[1]"),
        "sorted((a,b,c))[1]",
        "isinstance(middle(3,4,5),int)",
        "middle(5,1,7)==5",
        "middle(9,2,2)==2",
        "middle(-2,0,-1)==-1",
    ),
    case(
        "logic",
        "intersection",
        "Overlapping interval length must never be negative",
        "a, b, c, d",
        "min(b,d) - max(a,c)",
        ("abs(min(b,d)-max(a,c))", "0", "b-a"),
        "max(0,min(b,d)-max(a,c))",
        "intersection(0,5,2,7)==3",
        "intersection(1,2,4,7)==0",
        "intersection(5,8,0,3)==0",
        "intersection(1,8,2,4)==2",
    ),
    case(
        "logic",
        "minute",
        "Convert minute offsets to a signed whole hour floor",
        "offset",
        "int(offset / 60)",
        ("offset // 60",),
        "offset // 60",
        "minute(121)==2",
        "minute(-1)==-1",
        "minute(-61)==-2",
    ),
    case(
        "logic",
        "window",
        "Include the last item in the window",
        "items, start, end",
        "items[start:end]",
        ("items[start:end + 1]",),
        "items[start:end + 1]",
        "window([],0,1)==[]",
        "window([1,2,3],0,1)==[1,2]",
        "window([2,4],1,1)==[4]",
    ),
    case(
        "logic",
        "parity",
        "Detect odd values including negative inputs",
        "n",
        "n % 2 == 0",
        ("n > 0 and n % 2 == 1",),
        "n % 2 == 1",
        "isinstance(parity(4),bool)",
        "parity(3)",
        "parity(-3)",
    ),
    case(
        "logic",
        "balance",
        "Calculate net change after withdrawals",
        "credit, debit",
        "credit + debit",
        ("credit * debit",),
        "credit - debit",
        "balance(7,0)==7",
        "balance(7,2)==5",
        "balance(1,3)==-2",
    ),
    case(
        "api",
        "envelope",
        "Wrap each result in a data envelope",
        "item",
        "item",
        ("{'data': item}",),
        "{'data': item}",
        "isinstance(envelope({}),dict)",
        "envelope(7)=={'data':7}",
        "envelope(None)=={'data':None}",
    ),
    case(
        "api",
        "created",
        "Return HTTP 201 on creation and 409 for conflicts",
        "ok",
        "200 if ok else 409",
        ("201", "201 if ok else 409"),
        "201 if ok else 409",
        "created(False)==409",
        "created(True)==201",
        "created(1)==201 and created(0)==409",
    ),
    case(
        "api",
        "cursor",
        "Use null for a missing cursor and preserve zero",
        "value",
        "value or ''",
        ("value or None",),
        "value",
        "cursor(4)==4",
        "cursor(None) is None",
        "cursor(0)==0",
    ),
    case(
        "api",
        "header",
        "Normalize header values by trimming surrounding spaces",
        "value",
        "value.lstrip()",
        ("value.rstrip()", "value.strip()"),
        "value.strip()",
        "header(' x')=='x'",
        "header('abc ')=='abc'",
        "header(' a b ' )=='a b'",
    ),
    case(
        "api",
        "labels",
        "Expose labels as a list preserving order",
        "values",
        "tuple(values)",
        ("list(values)",),
        "list(values)",
        "len(labels([]))==0",
        "labels(('b','a'))==['b','a']",
        "labels(('x','x'))==['x','x']",
    ),
    case(
        "api",
        "message",
        "Return a response with both id and message fields",
        "key, text",
        "{'id':key}",
        ("{'message':text}", "{'id':key,'message':text}"),
        "{'id':key,'message':text}",
        "message(1,'x').get('id')==1",
        "message(3,'hi').get('message')=='hi'",
        "message(0,'')=={'id':0,'message':''}",
    ),
    missing(
        "square_root",
        "Fix missing square root import",
        "cmath_tools import sqrt",
        ("math import sqrt",),
        "math import sqrt",
        "(9)==3",
        "(2.25)==1.5",
    ),
    missing(
        "decode",
        "Restore JSON decode import",
        "json import parse",
        ("json import loads",),
        "json import loads",
        "('[]')==[]",
        "('false') is False",
    ),
    missing(
        "rounded",
        "Fix import for rounded ceiling values",
        "math import ceiling",
        ("math import floor", "math import ceil"),
        "math import ceil",
        "(1.2)==2",
        "(-1.2)==-1",
    ),
    missing(
        "average",
        "Repair average dependency",
        "statistics import avg",
        ("statistics import median",),
        "statistics import mean",
        "([1,3])==2",
        "([1,1,7])==3",
    ),
    case(
        "validation",
        "port",
        "Allow port numbers from one through 65535",
        "n",
        "-1 <= n <= 65535",
        ("n > 0",),
        "1 <= n <= 65535",
        "port(443)",
        "not port(0)",
        "not port(-1) and not port(65536) and port(65535)",
    ),
    case(
        "validation",
        "username",
        "Reject blank usernames after trimming",
        "s",
        "bool(s)",
        ("s != ' '", "bool(s.strip())"),
        "bool(s.strip())",
        "username('Ada')",
        "not username('   ')",
        "not username('\\t') and username(' A ')",
    ),
    case(
        "validation",
        "month",
        "Support all twelve calendar month numbers",
        "m",
        "1 <= m < 11",
        ("1 <= m <= 12",),
        "1 <= m <= 12",
        "month(1)",
        "month(12)",
        "month(11) and not month(13) and not month(0)",
    ),
    case(
        "validation",
        "pin",
        "Require exactly four ASCII digits",
        "s",
        "len(s)==4",
        ("len(s)==4 and s.isdigit()",),
        "len(s)==4 and s.isascii() and s.isdigit()",
        "pin('0007')",
        "not pin('abc4')",
        "not pin('１２３４')",
    ),
    case(
        "regression",
        "lookup",
        "Restore lookup of falsy values while preserving the default",
        "data, key, default",
        "data.get(key) or default",
        ("data.get(key,default)",),
        "data.get(key,default)",
        "lookup({},'a',3)==3",
        "lookup({'a':0},'a',3)==0",
        "lookup({'b':False},'b',True) is False",
    ),
    case(
        "regression",
        "suffix",
        "Preserve previous suffix handling when there is no dot",
        "path",
        "path.split('.')[-1]",
        ("''", "path.split('.')[-1] if '.' in path else ''"),
        "path.split('.')[-1] if '.' in path else ''",
        "suffix('x.txt')=='txt'",
        "suffix('README')==''",
        "suffix('notes')=='' and suffix('x.y.z')=='z'",
    ),
    case(
        "regression",
        "initial",
        "Restore empty sequence fallback without losing first item",
        "items",
        "items[0] if items else 0",
        ("None", "items[0] if items else None"),
        "items[0] if items else None",
        "initial([2,3])==2",
        "initial([]) is None",
        "initial(()) is None and initial([0])==0",
    ),
    case(
        "regression",
        "combine",
        "Combine lists preserving duplicates and order",
        "a, b",
        "sorted(a+b)",
        ("b+a", "a+b"),
        "a+b",
        "combine([1],[2])==[1,2]",
        "combine([2],[1])==[2,1]",
        "combine([4,4],[1])==[4,4,1]",
    ),
    coverage(
        "check_zero",
        "Cover zero and negative absolute values",
        "abs(x)",
        "x+1",
        "x",
        ("fn(0)==0",),
        "fn(0)==0 and fn(-2)==2",
    ),
    coverage(
        "check_limit",
        "Cover both sides of the inclusive ten limit",
        "x<=10",
        "x<10",
        "x<=11",
        ("fn(10) and not fn(11)",),
        "fn(10) and not fn(11)",
    ),
    coverage(
        "check_trim",
        "Cover surrounding whitespace for trim",
        "x.strip()",
        "x.lstrip()",
        "x.rstrip()",
        ("fn(' a ') == 'a'",),
        "fn(' a ') == 'a'",
    ),
    coverage(
        "check_double",
        "Cover positive and negative doubling",
        "2*x",
        "x+x+1",
        "2*abs(x)",
        ("fn(2)==5", "fn(-2)==-4 and fn(2)==4"),
        "fn(-2)==-4 and fn(2)==4",
    ),
)

PIN = "d7d16fffcbef1d3a836a3105d8bf8a2ce7bb590d297ded5cd31956ecd3baf7a1"


def records(cases):
    return [
        {
            "case": c.name,
            "category": c.category,
            "issue": c.issue,
            "allowed": [c.path],
            "relevant": [c.path],
            "snapshot_sha256": fingerprint(c.files()),
            "visible_sha256": digest(c.test([c.visible])),
            "oracle_sha256": digest(c.test(c.hidden)),
            "reference_plan_sha256": digest(c.plan(c.reference).encode()),
            "replay_sha256": identity([c.plan(p) for p in c.proposals]),
        }
        for c in cases
    ]


def manifest(cases=HELDOUT):
    data = records(cases)
    if (
        Counter(c.category for c in cases) != MIX
        or len({c.name for c in (*CASES, *cases)}) != len(CASES) + len(cases)
        or len({row["snapshot_sha256"] for row in data}) != len(cases)
        or identity(data) != PIN
    ):
        raise Blocked("SUITE_DRIFT")
    return data

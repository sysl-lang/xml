"""The XPath oracle: random expressions evaluated by libxml2 (MIT), written once to a fixture.

    python3 -I tests/xpath_oracle.py

writes `tests/xpath/oracle.txt`, which `sh/sysl/xml/xpath/oracle_tests.sysl` reads: every line is

    document <TAB> tag <TAB> expression <TAB> libxml2's value as a string

and the test evaluates the same expression with this package and compares. Tag `S` compares the two
strings exactly; tag `N` is a number, compared as one (libxml2 writes 15 significant digits where
XPath 1.0 asks for as many as tell the value apart, so a value is equal within 1e-13 relative).
Backslash, tab, newline and carriage return are written `\\\\`, `\\t`, `\\n` and `\\r`.

It is run by hand, offline, and its output checked in: the test needs neither Python nor libxml2.
libxml2 is reached through ctypes (the system's copy: macOS ships it). The seed is fixed, so the same
libxml2 makes the same file.

**The generator keeps to where libxml2 2.9 follows the Recommendation.** Expressions are typed as
they are made, so none is a type error; numbers become strings only where they are integers (libxml2
and XPath write fractions differently); a node-set is probed by its size and, for its first three
nodes and its last, by name, depth, sibling counts and string-value -- never by position among
namespace nodes, whose order is the implementation's choice; and no step follows an attribute step,
since libxml2 2.9's `following` and `preceding` from an attribute are empty where XPath has the
element's descendants and what precedes it. Those cases are the hand tests'.
"""

import ctypes
import ctypes.util
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "xpath")
SEED = 1999
PER_DOC = {"library.xml": 420, "names.xml": 300, "tree.xml": 300}

NS = {"d": "urn:default", "a": "urn:a", "b": "urn:b", "a2": "urn:a2"}

VOCAB = {
    "library.xml": {
        "elements": ["library", "shelf", "book", "title", "author", "magazine", "note", "counts", "n"],
        "attributes": ["label", "floor", "code", "year", "price", "issue"],
        "literals": ["Ann", "Alpha", "b1", "s2", "1999", "7", "12.50", "", "e", "A", " 4 "],
        "pis": ["note", "trailer"],
    },
    "names.xml": {
        "elements": ["d:root", "d:item", "a:item", "a:part", "b:part", "d:part", "b:list", "b:entry", "d:entry",
                     "d:em", "a2:part", "item", "part", "a:*", "b:*", "d:*"],
        "attributes": ["n", "kind", "a:kind", "b:flag", "id", "a:*"],
        "literals": ["one", "p1", "x", "urn:a", "e2", "", "two", "1"],
        "pis": [],
    },
    "tree.xml": {
        "elements": ["t", "a", "b", "c", "d", "e", "f"],
        "attributes": ["x"],
        "literals": ["1", "2", "3", "x", "y", "", "45"],
        "pis": ["p"],
    },
}

FORWARD = ["child", "descendant", "descendant-or-self", "following-sibling", "following", "self"]
REVERSE = ["parent", "ancestor", "ancestor-or-self", "preceding-sibling", "preceding"]


class Gen:
    def __init__(self, rng, vocab):
        self.r = rng
        self.v = vocab

    def pick(self, xs):
        return xs[self.r.randrange(len(xs))]

    # -- node-sets ------------------------------------------------------------------------------------

    def node_test(self, axis):
        k = self.r.random()
        if k < 0.55:
            return self.pick(self.v["elements"])
        if k < 0.7:
            return "*"
        if k < 0.82:
            return "node()"
        if k < 0.92:
            return "text()"
        if k < 0.96:
            return "comment()"
        if self.v["pis"] and self.r.random() < 0.6:
            return "processing-instruction('%s')" % self.pick(self.v["pis"])
        return "processing-instruction()"

    def step(self, depth):
        k = self.r.random()
        if k < 0.08:
            return "."
        if k < 0.14:
            return ".."
        axis = self.pick(FORWARD + REVERSE) if self.r.random() < 0.6 else "child"
        s = self.node_test(axis)
        s = s if axis == "child" and self.r.random() < 0.7 else "%s::%s" % (axis, s)
        for _ in range(self.r.choice([0, 0, 0, 1, 1, 2])):
            s += "[%s]" % self.pred(depth - 1, False)
        return s

    def attr_step(self):
        s = "@" + self.pick(self.v["attributes"] + ["*"])
        if self.r.random() < 0.2:
            s += "[%s]" % self.pred(0, True)
        return s

    def rel(self, depth, attr_ok=True):
        steps = [self.step(depth) for _ in range(self.r.choice([1, 1, 2, 2, 3]))]
        out = steps[0]
        for s in steps[1:]:
            out += self.pick(["/", "/", "//"]) + s
        if attr_ok and self.r.random() < 0.2:
            out += self.pick(["/", "//"]) + self.attr_step()
        return out

    def nodeset(self, depth, attr_ok=True):
        k = self.r.random()
        if depth <= 0 or k < 0.45:
            return self.pick(["/", "//", "/"]) + self.rel(depth, attr_ok) if self.r.random() < 0.8 else self.rel(depth, attr_ok)
        if k < 0.65:
            return "%s | %s" % (self.nodeset(depth - 1, attr_ok), self.nodeset(depth - 1, attr_ok))
        if k < 0.85:
            return "(%s)[%s]" % (self.nodeset(depth - 1, attr_ok), self.pred(depth - 1, attr_ok))
        if k < 0.92 and "code" in self.v["attributes"]:
            return "id(%s)" % self.pick(["'b1 b3'", "'s2'", "//note", "'b5 b4 b4'", "''"])
        return "(%s)/%s" % (self.nodeset(depth - 1, False), self.rel(depth - 1, attr_ok))

    # -- predicates -----------------------------------------------------------------------------------

    def pred(self, depth, attr_ctx):
        k = self.r.random()
        if k < 0.25:
            return self.pick(["1", "2", "3", "last()", "last() - 1"])
        if k < 0.45:
            return "position() %s %s" % (self.pick(["=", "!=", "<", ">", "<=", ">="]), self.pick(["1", "2", "last()", "last() - 1"]))
        if attr_ctx:
            return self.pick([". = '%s'" % self.pick(self.v["literals"]), "string-length(.) > 1", ". > 2", "not(. = '')"])
        return self.boolean(depth)

    # -- numbers, strings, booleans --------------------------------------------------------------------

    def integer(self, depth):
        k = self.r.random()
        if depth <= 0 or k < 0.35:
            return self.pick(["0", "1", "2", "3", "10", "-1"])
        if k < 0.65:
            return "count(%s)" % self.nodeset(depth - 1)
        if k < 0.85:
            return "string-length(%s)" % self.string(depth - 1)
        return "%s(%s)" % (self.pick(["floor", "ceiling", "round"]), self.number(depth - 1))

    def number(self, depth):
        k = self.r.random()
        if depth <= 0 or k < 0.2:
            return self.pick(["0", "1", "2.5", "0.5", "-1.5", "100", "3", "0.25", ".75", "7."])
        if k < 0.35:
            return self.integer(depth - 1)
        if k < 0.5:
            return "sum(%s)" % self.nodeset(depth - 1)
        if k < 0.6:
            return "number(%s)" % self.pick([self.string(depth - 1), self.nodeset(depth - 1)])
        if k < 0.85:
            return "(%s %s %s)" % (self.number(depth - 1), self.pick(["+", "-", "*", "div", "mod"]), self.number(depth - 1))
        if k < 0.92:
            return "-%s" % self.number(depth - 1)
        return "%s(%s)" % (self.pick(["floor", "ceiling", "round"]), self.number(depth - 1))

    def string(self, depth):
        k = self.r.random()
        if depth <= 0 or k < 0.2:
            return "'%s'" % self.pick(self.v["literals"])
        if k < 0.35:
            return "string(%s)" % self.nodeset(depth - 1)
        if k < 0.45:
            return "%s(%s)" % (self.pick(["name", "local-name", "namespace-uri"]), self.nodeset(depth - 1))
        if k < 0.55:
            return "concat(%s, %s)" % (self.string(depth - 1), self.string(depth - 1))
        if k < 0.65:
            args = [self.string(depth - 1), self.number(depth - 1)]
            if self.r.random() < 0.6:
                args.append(self.number(depth - 1))
            return "substring(%s)" % ", ".join(args)
        if k < 0.75:
            return "%s(%s, %s)" % (self.pick(["substring-before", "substring-after"]), self.string(depth - 1), self.string(depth - 1))
        if k < 0.82:
            return "translate(%s, '%s', '%s')" % (self.string(depth - 1), self.pick(["abc", "e1", "pnA", " "]), self.pick(["", "X", "xyz", "-"]))
        if k < 0.9:
            return "normalize-space(%s)" % self.string(depth - 1)
        return "string(%s)" % self.integer(depth - 1)

    def boolean(self, depth):
        k = self.r.random()
        if depth <= 0 or k < 0.1:
            return self.pick(["true()", "false()", self.nodeset(0)])
        op = self.pick(["=", "!=", "<", "<=", ">", ">="])
        if k < 0.35:
            other = self.r.choice([self.string(depth - 1), self.number(depth - 1), self.nodeset(depth - 1), self.boolean(depth - 1)])
            return "%s %s %s" % (self.nodeset(depth - 1), op, other) if self.r.random() < 0.6 else "%s %s %s" % (other, op, self.nodeset(depth - 1))
        if k < 0.5:
            return "%s %s %s" % (self.number(depth - 1), op, self.number(depth - 1))
        if k < 0.6:
            return "%s %s %s" % (self.string(depth - 1), self.pick(["=", "!="]), self.string(depth - 1))
        if k < 0.7:
            return "%s(%s)" % (self.pick(["not", "boolean"]), self.r.choice([self.boolean(depth - 1), self.nodeset(depth - 1), self.number(depth - 1), self.string(depth - 1)]))
        if k < 0.8:
            return "%s(%s, %s)" % (self.pick(["contains", "starts-with"]), self.string(depth - 1), self.string(depth - 1))
        if k < 0.85:
            return "lang('%s')" % self.pick(["en", "fr", "EN", "e"])
        return "(%s %s %s)" % (self.boolean(depth - 1), self.pick(["and", "or"]), self.boolean(depth - 1))


class LibXml2:
    def __init__(self):
        lib = ctypes.CDLL(ctypes.util.find_library("xml2") or "libxml2.dylib")
        lib.xmlReadFile.restype = ctypes.c_void_p
        lib.xmlReadFile.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]
        lib.xmlXPathNewContext.restype = ctypes.c_void_p
        lib.xmlXPathNewContext.argtypes = [ctypes.c_void_p]
        lib.xmlXPathRegisterNs.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
        lib.xmlXPathEvalExpression.restype = ctypes.c_void_p
        lib.xmlXPathEvalExpression.argtypes = [ctypes.c_char_p, ctypes.c_void_p]
        lib.xmlXPathCastToString.restype = ctypes.c_void_p
        lib.xmlXPathCastToString.argtypes = [ctypes.c_void_p]
        lib.xmlXPathFreeObject.argtypes = [ctypes.c_void_p]
        self.lib = lib

    def open(self, path):
        doc = self.lib.xmlReadFile(path.encode(), None, 1 << 14)  # XML_PARSE_NOCDATA
        ctx = self.lib.xmlXPathNewContext(doc)
        # The context node, `xmlXPathContext.node`, the pointer after `doc`: the document itself, which
        # is what the sysl side evaluates from. Left NULL, every relative path would be empty.
        ctypes.c_void_p.from_address(ctx + ctypes.sizeof(ctypes.c_void_p)).value = doc
        for p, uri in NS.items():
            self.lib.xmlXPathRegisterNs(ctx, p.encode(), uri.encode())
        return ctx

    def string(self, ctx, expr):
        o = self.lib.xmlXPathEvalExpression(expr.encode(), ctx)
        if not o:
            return None
        s = ctypes.string_at(self.lib.xmlXPathCastToString(o)).decode()
        self.lib.xmlXPathFreeObject(o)
        return s


def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def main():
    x = LibXml2()
    rng = random.Random(SEED)
    lines = []
    refused = 0
    for name, count in PER_DOC.items():
        ctx = x.open(os.path.join(DOCS, name))
        g = Gen(rng, VOCAB[name])
        for k in range(count):
            kind = k % 4
            depth = rng.choice([1, 2, 2, 3])
            probes = []
            if kind == 0:
                ns = g.nodeset(depth)
                n = x.string(ctx, "count(%s)" % ns)
                if n is None:
                    refused += 1
                    continue
                probes.append(("S", "count(%s)" % ns))
                picks = sorted(set([i for i in (1, 2, 3) if i <= int(n)] + ([int(n)] if int(n) > 0 else [])))
                for i in picks:
                    node = "(%s)[%d]" % (ns, i)
                    probes.append(("S", "concat(name(%s), '|', count(%s/ancestor-or-self::node()), '|', "
                                        "count(%s/preceding-sibling::node()), '|', count(%s/following-sibling::node()), '|', string(%s))"
                                   % (node, node, node, node, node)))
            elif kind == 1:
                probes.append(("N", g.number(depth)))
            elif kind == 2:
                probes.append(("S", g.string(depth)))
            else:
                probes.append(("S", g.boolean(depth)))
            for tag, expr in probes:
                v = x.string(ctx, expr)
                if v is None:
                    refused += 1
                    continue
                lines.append("%s\t%s\t%s\t%s" % (name, tag, esc(expr), esc(v)))
    with open(os.path.join(DOCS, "oracle.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("%d probes written, %d refused by libxml2" % (len(lines), refused))


main()

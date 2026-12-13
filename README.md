# xml

XML 1.0 and Namespaces in XML 1.0 for [sysl](https://github.com/sysl-lang/sysl): read into an indexed
tree or as a stream of events, and written back out with the escaping done; and XPath 1.0, complete,
over the tree. Well-formedness only; no validation.

It is pure sysl. The cursor, the byte tables and the numeric-reference digits the pull reader uses
come from [sysl-lang/parsing](https://github.com/sysl-lang/parsing); everything XML-shaped is here.

```sysl
import sh.sysl.xml.*

val t = parse_bytes(entry_bytes)?                        // a Tree, or an XmlError with line:col and a reason
val book = t.document_element().unwrap()                 // nodes are indices into the tree

t.child(book, "sheets") match
    Some(sheets) ->
        for sheet in t.elements_named(sheets, "sheet")
            println(t.attr(sheet, "name"), t.attr_ns(sheet, REL, "id"))   // `r:id`, whatever the prefix
    None -> ()

val again = t.to_xml(0)?                                 // the whole tree, written back

var r = reader(sheet_xml)                                // a 50 MB sheet need not become a tree

loop
    r.next()? match
        Start(name, _, _) -> if name.local == "c" then count += 1
        Text(s) -> total += parse_long(s)?
        Eof -> break
        _ -> ()

var w = writer()

w.declaration(Some(true))
w.open("worksheet")
w.ns("", MAIN)
w.element("v", "42")
w.close()

val text = w.finish()?                                   // the same bytes for the same calls
```

```sysl
import sh.sysl.xml.xpath.*

val q = compile("//r:sheet[@state != 'hidden']/@name", ns)?   // ns: prefix -> URI, a Map[string, string]

for n in q.select(t, 0)?                                 // the attribute nodes, in document order
    println(string_value(t, n))

val total = compile("sum(//c/v)")?.eval_number(t, 0)?    // a real, NaN and all
```

## Using it

```hocon
dependencies {
  xml { git = "github.com/sysl-lang/xml", version = "0.3.1" }
}
```

The modules are **`sh.sysl.xml`** and **`sh.sysl.xml.xpath`**.

## The surface

```sysl
// Reading into a tree
parse(text: string) -> Result[Tree, XmlError]                     // a document: one root element
parse_content(text: string) -> Result[Tree, XmlError]             // content: any mix, the inside of an element
parse_bytes(bytes: []const u8) -> Result[Tree, XmlError]          // checked as UTF-8 first
text_of(bytes: []const u8) -> Result[string, XmlError]            // that check alone, for `reader`
parse_with(text: string, document: bool, opts: ParseOptions) -> Result[Tree, XmlError]
is_well_formed(text: string, document: bool) -> bool

struct ParseOptions                     // parse_options() is the default
    namespaces: bool                    // true: names resolved, xmlns attributes taken out
    keep_cdata: bool                    // false: CDATA merged into the text around it
    strip_whitespace: bool              // false: whitespace-only text kept
    max_depth: usize                    // MAX_DEPTH = 256 nested elements
    max_entity_depth: usize             // MAX_ENTITY_DEPTH = 32 nested entity references
    max_entity_bytes: usize             // MAX_ENTITY_BYTES = 10 000 000 bytes of expansion in all

// The tree: nodes are indices; node 0 is the root, a DocumentNode, whether the text was a document or not
struct Tree
    nodes: Buf[Node]
    document: bool                      // parsed as a document
    version, encoding: string           // as the declaration said, or ""
    standalone: Option[bool]
    doctype: Option[Doctype]            // name, public_id, system_id, subset as written
    skipped: Buf[string]                // entity references recognised and not expanded (external ones)
    ids: Buf[IdDecl]                    // attributes the internal subset declares of type ID: element, attr
    len, kind(i), name(i), parent(i), children(i)
    document_element(self) -> Option[usize]                       // the root element, if a document
    is_document(self) -> bool
    attr(self, i, local) -> Option[string]                        // by local name, any namespace
    attr_ns(self, i, ns, local) -> Option[string]                 // "" is no namespace
    child(self, i, local) / child_ns(self, i, ns, local) -> Option[usize]
    elements(self, i) / elements_named(self, i, local) -> Buf[usize]
    text_content(self, i) -> string                               // text and CDATA, all the way down
    same(self, i, other: Tree, j) -> bool                         // the same subtree, wherever it sits
    serialize(self, i, opts: SerializeOptions) -> Result[string, XmlError]
    to_xml(self, i) -> Result[string, XmlError]                   // content, the declaration at the root
    add_element / add_attr / add_ns / add_text / add_cdata / add_comment / add_pi   // building by hand
empty_tree() -> Tree

enum NodeKind  DocumentNode | ElementNode | TextNode | CDataNode | CommentNode | PiNode
struct Node    kind, parent, first, last, next, prev, name: Name, value: string, attrs: Buf[Attr], ns: Buf[NsDecl]

struct SerializeOptions                 // serialize_options() is content, no declaration, no indent
    document: bool                      // refuse a value that is not a document
    declaration: bool                   // <?xml version encoding="UTF-8" standalone?> first
    indent: bool                        // element-only content on lines of its own, two spaces a level

// Names and errors
struct Name    qname, prefix, local, ns: string;  is(self, ns, local) -> bool;  name_of(prefix, local, ns)
struct Attr    name: Name, value: string
struct NsDecl  prefix: string, uri: string            // prefix "" is the default namespace
struct XmlError  reason, message: string, line, col, offset, node: usize
val XML_NS, XMLNS_NS

// Name characters, by Unicode code point (XML 1.0 fifth edition, productions [4] and [4a]); for
// mapping identifiers to XML names, as ISO SQL/XML does (`foo bar` -> `foo_x0020_bar`)
is_name_start_char(c: u32) -> bool      // ':' '_' A-Z a-z, and the ranges above ASCII up to U+EFFFF
is_name_char(c: u32) -> bool            // those, and '-' '.' 0-9 U+00B7 U+0300-U+036F U+203F-U+2040
is_ncname_start_char(c: u32) -> bool    // is_name_start_char, but never ':' (Namespaces 1.0)
is_ncname_char(c: u32) -> bool          // is_name_char, but never ':'
// Surrogates, U+FFFE, U+FFFF and everything past U+EFFFF are in none of them.

// Reading as a stream
reader(text: string) -> Reader
struct Reader
    next(*self) -> Result[Event, XmlError]
    depth -> usize
    version, encoding: string, standalone: Option[bool]   // read before the first event

enum Event
    Start(name: Name, attrs: Buf[Attr], decls: Buf[NsDecl])   // <e/> is a Start and then an End
    End(name: Name)
    Text(text: string) | CData(text: string) | Comment(text: string) | Pi(target, data)
    Doctype(name: string)
    Eof                                                       // asked again, answers it again

// Writing as a stream
writer() -> XmlWriter
struct XmlWriter
    declaration(*self, standalone: Option[bool] = None)       // <?xml version="1.0" encoding="UTF-8"?>
    open(*self, name: string)
    attr(*self, name: string, value: string)
    ns(*self, prefix: string, uri: string)
    text(*self, text: string)
    cdata(*self, text: string)                                // ]]> is split across two sections
    comment(*self, text: string)
    pi(*self, target: string, data: string)
    close(*self)                                              // `/>` if nothing went inside
    element(*self, name: string, text: string)                // open, text, close
    finish(self) -> Result[string, XmlError]                  // the first mistake, if one was made

// XPath 1.0 (module sh.sysl.xml.xpath)
compile(expr: string, ns: Map[string, string] = map()) -> Result[XPath, XPathError]   // prefix -> URI
struct XPath
    eval(self, tree, context: usize, vars = no_vars()) -> Result[XPathValue, XPathError]
    eval_at(self, tree, context: XNode, vars = no_vars())             // an attribute or namespace node as context
    select(self, tree, context, vars) -> Result[Buf[XNode], XPathError]   // `type` unless a node-set
    eval_string / eval_number / eval_boolean(self, tree, context, vars)   // converted as string(), number(), boolean()
enum XPathValue  NodeSet(nodes: Buf[XNode]) | Str(s: string) | Num(n: real) | Bool(b: bool)
struct XNode     node: usize, kind: XKind, index: usize;  tree_node(i) -> XNode
enum XKind       TreeNode | NamespaceNode | AttributeNode
struct XPathError  reason, message: string, offset: usize
no_vars() -> Map[string, XPathValue]                       // variables keyed `local` or `{uri}local`
string_value(tree, n) / local_name / namespace_uri / qualified_name(tree, n) -> string
in_scope_namespaces(tree, el) -> Buf[NsDecl]               // what an element's namespace nodes are
string_of(tree, v) -> string;  number_of(tree, v) -> real;  boolean_of(v) -> bool
number_to_string(x: real) -> string;  string_to_number(s: string) -> real;  xpath_round(x: real) -> real
```

**One error type, with a stable reason.** Every refusal, reading or writing, is an `XmlError`. Its
`reason` is one word naming the rule broken, for a caller to match on or map to codes of its own;
`message` is for people and may change wording. A reading error has `line` and `col` (from 1, the
column in characters) and the byte `offset`, and displays as `line:col: message`; a tree-writing
error names the node at fault in `node`. The reasons:

- reading: `unexpected_eof`, `invalid_char`, `invalid_utf8`, `name`, `xml_declaration`, `version`,
  `encoding`, `standalone`, `doctype`, `markup_declaration`, `pe_in_internal_subset`, `comment`, `pi`,
  `cdata`, `cdata_end_in_text`, `tag`, `mismatched_tag`, `unclosed_element`, `attribute`,
  `duplicate_attribute`, `lt_in_attribute`, `reference`, `char_reference`, `undeclared_entity`,
  `recursive_entity`, `unparsed_entity`, `external_entity_in_attribute`, `entity_content`,
  `namespace`, `not_a_document`, `depth_limit`, `entity_depth_limit`, `entity_expansion_limit`;
- writing a tree: `invalid_char`, `comment`, `pi`, `name`, `namespace`, `duplicate_attribute`,
  `version`, `not_a_document`, and `node` (no such node, or a document node below the root);
- the streaming writer: `name`, `namespace`, `comment`, `pi`, `invalid_char`, `unclosed_element`,
  `not_a_document`, and `order` (a call made where it may not be).

**The pull reader gives the same reason as the tree parser for the same fault.** It does not read the
DTD, so the reasons that only a DTD can cause (the entity ones, `pe_in_internal_subset`, the limits)
never come from it; a reference to an entity a DOCTYPE declares is `undeclared_entity` there, where
`parse` would expand it. It has no depth limit: it keeps one name per open element and never
recurses.

**What reading hands back is what XML 1.0 says the document contains.** Line ends are `\n`, CRLF and
a lone CR alike. An attribute value has each tab, newline and carriage return turned into a space and
its references replaced, so `&#10;` is how a value keeps a newline. The pull reader's text is a slice
of the input wherever nothing in it was replaced, so a sheet of numbers is read without copying it.

**Whitespace between elements is text**, because XML says so; `strip_whitespace` drops it from a tree,
and a consumer of events skips it. Whitespace outside the root element is not an event at all.

**The internal DTD subset is read by `parse`.** Its general entities are expanded, within the three
limits, which stop an exponential (billion laughs) or quadratic expansion and recursion; its attribute
defaults are applied, and an attribute of a non-`CDATA` type is normalised further.

**What is written reads back as the tree it came from**, under the options it was read with, but for
these normalisations: adjacent text nodes merge and empty ones vanish; a CDATA section holding `]]>`
or a carriage return is split around it; a processing instruction's data loses leading whitespace;
the declaration is written only when asked for; indentation adds whitespace text. A tree that cannot
be written as well-formed XML (a character XML forbids, `--` in a comment, a name that is not one, a
conflicting namespace declaration, two attributes with one name) is refused rather than written. A
namespace a name needs and no declaration in scope gives is declared where it is needed, with a made-up
prefix for an attribute.

**The streaming writer holds its mistakes rather than stopping on them** and `finish` answers the
first. Nothing is indented or reordered, so the same calls make the same bytes.

## XPath 1.0

**All of the 1999 Recommendation**: the full grammar with §3.7's lexical rules (an operator name, a
`*` that multiplies, a function name, an axis name, each told apart as the spec says), the thirteen
axes, every node test, predicates with proximity position counted backwards on the four reverse axes,
variables, `|`, the four types and their conversions, and all 27 core functions. `id()` finds elements
by the attributes the internal DTD subset declares of type `ID` (`Tree.ids`); a document without one
has no IDs, as §4.1 says.

**An `XNode` is the tree node, or an attribute or namespace node inside its element.** The tree keeps
attributes and namespace declarations in their element, so an XPath node is a node index, a kind, and
an index into the element's `attrs` or its in-scope namespaces. Document order is exact: an element,
then its namespace nodes, then its attributes, then its children. An element's namespace nodes are
the declarations it makes, then each ancestor's that no nearer one hides, then `xml`; `xmlns=""`
takes the default out of scope. A run of adjacent text and CDATA siblings (CDATA kept apart, or a tree
built by hand) is one text node, and an empty one is none, since XPath has neither. A tree read with
namespaces off has only `xml` in scope, and its `xmlns` attributes are not attribute nodes.

**Prefixes resolve when compiling**, through the map handed to `compile` (`xml` is always bound); an
unprefixed name test is in no namespace, whatever default a document declares. A variable is bound
by expanded name: `$v` is `"v"`, `$p:v` is `"{uri}v"`.

**Numbers are IEEE 754 doubles throughout**: NaN, both infinities and negative zero survive every
operator and function (`1 div round(-0.5)` is `-Infinity`), `mod` keeps the dividend's sign, no multiply
is fused into an add, and `string()` writes a number as §4.2 says: `NaN`, `Infinity`, `0` for either
zero, an integer without a point, anything else with the shortest digits that read back as the same
double, never in exponent form (`1e21` is `1000000000000000000000`). `number()` reads only XPath's
`Number` with optional whitespace and minus: `1e3`, `+5` and `Infinity` are NaN.

**Errors have a stable `reason` and the byte `offset`** they are at. Compiling: `empty`, `char`,
`literal`, `name`, `axis`, `operator`, `syntax`, `function`, `arity`, `prefix`. Evaluating: `variable`
(unbound), `type` (a non-node-set where one is needed: a step or predicate after it, `|`, `count`, `sum`
and the three name functions) and `context` (a node the tree does not have).

## Not here, on purpose

- **External entities and the external DTD subset are never fetched.** Nothing here opens a file or a
  socket, so a document cannot make this package read anything a caller did not hand it. A reference
  to an external parsed entity is recognised, recorded in `Tree.skipped` and not expanded, as XML 1.0
  §4.4.3 allows a non-validating processor; one in an attribute value is refused.
- **Validation.** Element declarations, attribute-list declarations and notations are checked for
  shape and not enforced: this is a non-validating processor.
- **Encodings other than UTF-8.** A `string` is UTF-8 by construction, and `parse_bytes`/`text_of`
  refuse bytes that are not; a declaration naming another encoding is refused (`encoding`) rather than
  misread. UTF-16, which a conforming processor must also take, is absent, as is everything else.
- **XML 1.1** and Namespaces 1.1. A `version="1.1"` is read with 1.0's rules; prefix undeclaration
  (`xmlns:p=""`) is refused.

## Tests

`sysl test .` runs 573 tests, 94 of them XPath's. They need `python3` on the path for the oracle, and `curl`, `shasum`
and `tar` and the network the first time, to fetch James Clark's `xmltest`. The suite is checked
against:

- **The W3C XML Conformance Test Suite, University of Edinburgh parts** (`xmlts20130923`, checked in
  under `tests/xmlconf` with its notice): the XML 1.0 errata suites for the 2nd, 3rd and 4th editions
  and the Namespaces 1.0 suite. 469 cases run — 336 valid and 55 invalid, which must parse (and be
  written back and parse to the same tree), and 78 not-well-formed, which must be refused; 22 are
  skipped, each counted under its reason (10 in another encoding, 9 optional errors, 1 depending on an
  external entity, 1 XML 1.1, 1 for an earlier edition only). The test asserts that exact tally.
- **James Clark's `xmltest`** from the same suite, fetched from w3.org and checked against its SHA-256
  rather than kept here, since its licence allows it to be passed on only as the original archive:
  all 181 standalone not-well-formed cases are refused by `parse`; the pull reader refuses 132 and
  accepts the 49 whose fault lies inside a markup declaration it steps over, a list the test pins; of
  the 132, the two give the same reason for 114, and the 18 others (also pinned) are where the reader
  stops at a reference to an entity the DOCTYPE declares, which `parse` expands and finds the fault in; and
  53 standalone valid cases are read and written in canonical form, byte for byte equal to the suite's
  output.
- **Python's expat**, on fixtures that include the five parts of an `.xlsx` as Excel writes them and
  three written for the corners: names, values and namespaces are compared line by line, through both
  the tree and the events.
- **libxml2 (MIT), for XPath**: 1,174 probes of random typed expressions over three documents
  (`tests/xpath/`), each with the value libxml2 gave it, generated once by `tests/xpath_oracle.py` and
  checked in, so the test needs neither; strings must match exactly and numbers to libxml2's 15
  digits. The generator stays out of the corners where libxml2 2.9 departs from the Recommendation
  (`following`/`preceding` from an attribute, how it writes fractions) and off the order of namespace
  nodes, which is the implementation's to choose; hand tests cover those, with §2.5's examples and
  every function definition's.
- **Round trips**: random trees, every fixture and every conformance case that parses, written out
  and read back as the same tree.
- **Edges and refusals**: each reason reached at least once, by the tree parser, the pull reader (which
  must agree with the parser on each), the tree serializer and the streaming writer; the limits at and
  one past their bounds; the byte order mark, empty and whitespace-only input, CDATA and
  processing-instruction corners and namespace scoping.

Under AddressSanitizer (`SYSL_EXTRA_CFLAGS="-fsanitize=address -g" sysl test .`, instrumentation
confirmed) all 564 pass with no report.

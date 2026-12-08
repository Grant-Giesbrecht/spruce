"""Document model and rule types.

A rule is a dict (normally loaded from a TOML file) with a `type` key naming one of RULE_TYPES.
To add a new rule type, write a function `(doc, rule, ctx) -> None` that modifies `doc` and
register it in RULE_TYPES.
"""

import bisect
import html
import re


NBSP = chr(0xA0)


def decode_text(data):
	"""Decode bytes from a file or pipe: UTF-8 (with or without a BOM), or UTF-16 with a BOM.

	UTF-16 matters on Windows: PowerShell 5.1's `>` and Out-File write UTF-16 by default.
	Bytes that aren't valid UTF-8 are replaced rather than failing.
	"""
	if data.startswith((b"\xff\xfe", b"\xfe\xff")):
		return data.decode("utf-16")
	return data.decode("utf-8-sig", errors="replace")


def markup_keeping_whitespace(markup):
	"""Split a markup string into segments where whitespace runs are text and the rest is markup.
	
	Rules that generate structure (tables, templates) use this so the plain text keeps its word and
	line breaks: later rules then see "a b" rather than "ab", and ^/$ still match at line edges.
	"""
	return [(not part.isspace(), part) for part in re.split(r"(\s+)", markup) if part]


class RuleError(Exception):
	"""A rule could not be found, loaded, or applied."""


##############################################################################
# Document model
##############################################################################

class Doc:
	"""Text interleaved with markup.

	Rules transform the text parts and insert markup between them. Because markup added by one rule
	is kept separate from the original text, later rules never match inside it, and regex anchors
	like ^ and $ only ever see the original text.
	"""

	def __init__(self, text):
		self.segs = [(False, text)]  # list of (is_markup, string)
		self.html = False  # set by rules that emit HTML; text is escaped on render

	def plain(self):
		"""The text with all markup removed."""
		return "".join(s for m, s in self.segs if not m)

	def map_text(self, fn):
		"""Apply fn to every text segment (markup is untouched)."""
		self.segs = [(m, s if m else fn(s)) for m, s in self.segs]

	def add_prefix(self, markup):
		self.segs.insert(0, (True, markup))

	def add_suffix(self, markup):
		self.segs.append((True, markup))

	def wrap_spans(self, spans):
		"""Insert markup around ranges of the plain text.

		spans: list of (start, end, open_markup, close_markup), positions in plain-text coordinates.
		Opening tags go just before their first character (inside any existing markup at that point),
		closing tags go just after their last character, so new tags nest inside earlier ones.
		"""
		inserts = {}  # pos -> list of (sort_key, markup, is_open)
		for start, end, open_m, close_m in spans:
			if end <= start:
				continue
			# At a given position: closes first (innermost first), then opens (outermost first)
			inserts.setdefault(start, []).append(((1, -end), open_m, True))
			inserts.setdefault(end, []).append(((0, -start), close_m, False))

		positions = sorted(inserts)
		out = []
		pos = 0
		for is_markup, s in self.segs:
			if is_markup:
				out.append((True, s))
				continue
			a, b = pos, pos + len(s)
			cut = a
			# Only the positions inside this segment (bisect keeps this fast for big documents)
			for p in positions[bisect.bisect_left(positions, a):bisect.bisect_right(positions, b)]:
				items = sorted(inserts[p], key=lambda x: x[0])
				# Closing tags belong to the segment holding char p-1, opening to the one holding char p
				closes = [m for k, m, is_open in items if not is_open and p > a]
				opens = [m for k, m, is_open in items if is_open and p < b]
				if not closes and not opens:
					continue
				if p > cut:
					out.append((False, s[cut - a:p - a]))
					cut = p
				out.extend((True, m) for m in closes)
				out.extend((True, m) for m in opens)
			if cut < b:
				out.append((False, s[cut - a:]))
			pos = b
		self.segs = out

	def expand_text(self, fn):
		"""Replace each text segment with the list of (is_markup, str) segments fn(text) returns."""
		out = []
		for m, s in self.segs:
			out.extend([(m, s)] if m else fn(s))
		self.segs = [(m, s) for m, s in out if s]

	def splice(self, edits):
		"""Replace ranges of the plain text with new segments.

		edits: list of (start, end, segments) in plain-text coordinates, where segments is a list of
		(is_markup, str). start == end inserts. Replacements go just before the text character at
		`start` (after any markup already there); inserts at the very end go after the last text
		character. Markup inside a removed range is kept, so existing tags stay balanced.
		Overlapping edits after the first are ignored.
		"""
		edits = sorted(edits, key=lambda e: (e[0], e[1]))
		clean, last = [], 0
		for a, b, rep in edits:
			if a < last:
				continue
			clean.append((a, b, rep))
			last = b

		total = sum(len(s) for m, s in self.segs if not m)
		out, buf = [], []

		def flush():
			if buf:
				out.append((False, "".join(buf)))
				buf.clear()

		def emit(rep):
			for seg in rep:
				if seg[0]:
					flush()
					out.append(seg)
				else:
					buf.append(seg[1])

		i = 0
		n_edits = len(clean)
		k = 0  # plain-text index of the next character
		last_text = max((n for n, (m, _s) in enumerate(self.segs) if not m), default=-1)
		for n, (m, s) in enumerate(self.segs):
			if m:
				flush()
				out.append((m, s))
				continue
			for ch in s:
				while i < n_edits and clean[i][0] == k:
					emit(clean[i][2])
					if clean[i][1] > k:
						break
					i += 1
				if i < n_edits and clean[i][0] <= k < clean[i][1]:
					pass  # removed
				else:
					buf.append(ch)
				k += 1
				if i < n_edits and k >= clean[i][1] and clean[i][0] < k:
					i += 1
			if n == last_text:
				while i < n_edits and clean[i][0] >= total:
					emit(clean[i][2])
					i += 1
		flush()
		if last_text == -1:  # no text at all: inserts go at the end
			for _a, _b, rep in clean:
				out.extend(rep)
		self.segs = [(m, s) for m, s in out if s]

	def render(self):
		if self.html:
			return "".join(s if m else html.escape(s, quote=False) for m, s in self.segs)
		return "".join(s for m, s in self.segs)


##############################################################################
# Styling helpers
##############################################################################

def css_from(spec):
	"""Build a CSS string from a color string, raw CSS string, or table of style options."""
	if spec is None or spec == "":
		return None
	if isinstance(spec, str):
		return spec if ":" in spec else f"color: {spec};"
	parts = []
	if "color" in spec:
		parts.append(f"color: {spec['color']};")
	if "background" in spec:
		parts.append(f"background-color: {spec['background']};")
	if spec.get("bold"):
		parts.append("font-weight: bold;")
	if spec.get("italic"):
		parts.append("font-style: italic;")
	if spec.get("underline"):
		parts.append("text-decoration: underline;")
	if "style" in spec:
		parts.append(spec["style"])
	return " ".join(parts)


def tag_pair(spec, default_tag="span"):
	"""Return (open, close) markup for a style spec."""
	tag = default_tag
	if isinstance(spec, dict):
		tag = spec.get("tag", tag)
	css = css_from(spec)
	attrs = ""
	if css:
		attrs += f' style="{html.escape(css)}"'
	cls = spec.get("class") if isinstance(spec, dict) else None
	if cls:
		attrs += f' class="{html.escape(cls)}"'
	return f"<{tag}{attrs}>", f"</{tag}>"


def regex_flags(spec, default_multiline=True):
	flags = 0
	if spec.get("ignore_case", False):
		flags |= re.IGNORECASE
	if spec.get("multiline", default_multiline):
		flags |= re.MULTILINE
	if spec.get("dotall", False):
		flags |= re.DOTALL
	return flags


##############################################################################
# Rule types
##############################################################################

def _words_join(line, first_lower, sep=None, lower=False):
	lead = line[:len(line) - len(line.lstrip())]
	words = line.split()
	if not words:
		return line
	if lower:
		return lead + sep.join(w.lower() for w in words)
	out = [w[:1].upper() + w[1:].lower() for w in words]
	if first_lower:
		out[0] = out[0][:1].lower() + out[0][1:]
	return lead + "".join(out)


def _per_line(fn):
	return lambda s: "\n".join(fn(line) for line in s.split("\n"))


CASE_MODES = {
	"upper": str.upper,
	"lower": str.lower,
	"title": lambda s: re.sub(r"[^\W_]+(?:'[^\W_]+)?", lambda m: m.group(0)[:1].upper() + m.group(0)[1:].lower(), s),
	"camel": _per_line(lambda l: _words_join(l, first_lower=True)),
	"pascal": _per_line(lambda l: _words_join(l, first_lower=False)),
	"snake": _per_line(lambda l: _words_join(l, False, sep="_", lower=True)),
	"kebab": _per_line(lambda l: _words_join(l, False, sep="-", lower=True)),
}


def rule_case(doc, rule, ctx):
	mode = rule.get("mode", "upper").lower()
	if mode not in CASE_MODES:
		raise RuleError(f"unknown case mode '{mode}' (options: {', '.join(CASE_MODES)})")
	doc.map_text(CASE_MODES[mode])


def rule_replace(doc, rule, ctx):
	for sub in rule.get("subs", []):
		pat = re.compile(sub["pattern"], regex_flags(sub))
		rep = sub.get("replace", "")
		count = sub.get("count", 0)
		doc.map_text(lambda s: pat.sub(rep, s, count=count))


def rule_keywords(doc, rule, ctx):
	whole = rule.get("whole_word", True)
	flags = 0 if rule.get("case_sensitive", False) else re.IGNORECASE
	default_tag = rule.get("tag", "span")
	text = doc.plain()

	found = []
	for word, spec in rule.get("keywords", {}).items():
		pat = re.escape(word)
		if whole:
			pat = rf"(?<!\w){pat}(?!\w)"
		for m in re.finditer(pat, text, flags):
			found.append((m.start(), m.end(), spec))

	# Longest match wins where keywords overlap
	found.sort(key=lambda x: (x[0], -(x[1] - x[0])))
	spans, last_end = [], -1
	for start, end, spec in found:
		if start >= last_end:
			spans.append((start, end, *tag_pair(spec, default_tag)))
			last_end = end
	doc.wrap_spans(spans)
	doc.html |= rule.get("html", True)


def rule_regex(doc, rule, ctx):
	text = doc.plain()
	spans = []
	for pspec in rule.get("patterns", []):
		pat = re.compile(pspec["regex"], regex_flags(pspec))
		default_tag = pspec.get("tag", rule.get("tag", "span"))
		for m in pat.finditer(text):
			if "style" in pspec:
				spans.append((m.start(), m.end(), *tag_pair(pspec["style"], default_tag)))
			styles = pspec.get("styles", {})
			if isinstance(styles, list):
				styles = {i + 1: s for i, s in enumerate(styles)}
			for grp, spec in styles.items():
				grp = int(grp) if isinstance(grp, str) and grp.isdigit() else grp
				if spec in (None, "") or m.group(grp) is None:
					continue
				spans.append((m.start(grp), m.end(grp), *tag_pair(spec, default_tag)))
	doc.wrap_spans(spans)
	doc.html |= rule.get("html", True)


def rule_wrap(doc, rule, ctx):
	is_html = rule.get("html", True)
	vars_ = dict(rule.get("vars", {}))
	vars_.update(ctx.get("vars", {}))
	if is_html:
		vars_ = {k: html.escape(str(v), quote=True) for k, v in vars_.items()}  # safe in attributes too

	if rule.get("strip", True):
		# Trim leading blank lines and trailing whitespace, keeping indentation of the first line
		segs = doc.segs
		for i, (m, s) in enumerate(segs):
			if not m:
				segs[i] = (m, re.sub(r"\A(?:[ \t]*\n)+", "", s))
				if segs[i][1]:
					break
		for i in range(len(segs) - 1, -1, -1):
			m, s = segs[i]
			if not m:
				segs[i] = (m, s.rstrip())
				if segs[i][1]:
					break
		doc.segs = [(m, s) for m, s in segs if s]

	if rule.get("protect_blank_lines", False):
		# Markdown (eg. Obsidian) ends an HTML block at a blank line. A non-breaking space keeps
		# the line visually empty without counting as blank. Lines are judged on the whole text,
		# not per segment, so text that continues after a tag isn't mistaken for a new line.
		text = doc.plain()
		edits, pos = [], 0
		for line in text.split("\n"):
			if not line.strip(" \t"):
				edits.append((pos, pos + len(line), [(False, NBSP)]))
			pos += len(line) + 1
		doc.splice(edits)

	try:
		prefix = rule.get("prefix", "").format_map(vars_)
		suffix = rule.get("suffix", "").format_map(vars_)
	except KeyError as e:
		raise RuleError(f"template variable {e} not set (use --set {e.args[0]}=VALUE or add it to [vars])")
	if prefix:
		doc.add_prefix(prefix)
	if suffix:
		doc.add_suffix(suffix)
	doc.html |= is_html


def rule_chain(doc, rule, ctx):
	"""Run rules in order. Each entry in `rules` is one of:
		"name"                                   a rule name (or path)
		{ rule = "name", vars = { k = "v" } }    a rule plus variables for just that step
		{ type = "...", ... }                    an inline rule

	Variables: the caller wins, so values passed in (command line -s, or an outer chain) override
	this step's `vars`, which override this chain's [vars], which override the rule's own defaults.
	"""
	chain_vars = rule.get("vars", {})
	passed_in = ctx.get("vars", {})
	for step in rule.get("rules", []):
		if isinstance(step, str):
			target, step_vars = step, {}
		elif isinstance(step, dict) and "rule" in step:
			target, step_vars = step["rule"], step.get("vars", {})
		elif isinstance(step, dict) and "type" in step:
			target, step_vars = step, {}
		else:
			raise RuleError(f"bad entry in 'rules': {step!r} (use a rule name, or {{ rule = \"name\", vars = {{...}} }})")
		step_ctx = {**ctx, "vars": {**chain_vars, **step_vars, **passed_in}}
		apply_rule(doc, target, step_ctx)


RULE_TYPES = {
	"case": rule_case,
	"replace": rule_replace,
	"keywords": rule_keywords,
	"regex": rule_regex,
	"wrap": rule_wrap,
	"chain": rule_chain,
}

# Rule types with their own modules. Imported here (after the helpers they use are defined).
from .ruletypes import ansi, highlight, lines, script, table, template  # noqa: E402

RULE_TYPES.update({
	"ansi": ansi.rule_ansi,
	"lines": lines.rule_lines,
	"table": table.rule_table,
	"template": template.rule_template,
	"highlight": highlight.rule_highlight,
	"script": script.rule_script,
})


##############################################################################
# Applying rules
##############################################################################

def validate_rule(rule, source="rule"):
	if not isinstance(rule, dict) or rule.get("type") not in RULE_TYPES:
		raise RuleError(f"{source}: 'type' must be one of {', '.join(RULE_TYPES)}")
	return rule


def apply_rule(doc, rule, ctx):
	"""Apply one rule to doc.

	rule: a rule name or path (looked up with ctx["resolve"]), or a rule dict.
	ctx:  {"vars": {...}, "resolve": callable(name) -> (source, rule_dict), "stack": [...]}
	"""
	if isinstance(rule, dict):
		source, rule = "<inline rule>", validate_rule(rule)
	else:
		source, rule = ctx["resolve"](rule)
	stack = ctx.setdefault("stack", [])
	if source in stack and source != "<inline rule>":
		raise RuleError(f"rule chain loops back to {source}")
	stack.append(source)
	label = rule.get("_name", source)
	try:
		RULE_TYPES[rule["type"]](doc, rule, ctx)
	except re.error as e:
		raise RuleError(f"{label}: bad regex: {e}")
	except (KeyError, TypeError, IndexError, ValueError) as e:
		# eg. a missing setting, a capture group that doesn't exist, or "x" where a number belongs
		raise RuleError(f"{label}: malformed rule ({type(e).__name__}: {e})")
	except RuleError as e:
		raise type(e)(f"{label}: {e}") from None  # keep the error's type
	stack.pop()

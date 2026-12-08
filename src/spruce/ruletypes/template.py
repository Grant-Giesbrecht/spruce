"""`template` rule type: rewrite each regex match using a template.

	[[patterns]]
	regex = '^\\s*(\\w+):\\s+(.*)$'
	template = "- **{1}**: {2}"

Template fields: {0} whole match, {1} {2} ... numbered groups, {name} named groups, or any rule
variable ([vars] / -s). Python format specs work: {1:>8}, {1:.3}. Use {{ and }} for literal braces.

Conversions control how a value is inserted:
	{1}           as text (default): escaped in HTML output, and later rules can style it
	{1!url}       as a link address: percent-encoded and HTML-escaped, inserted as protected markup
	              (for href="..." and src="..."; later rules can't touch it)
	{1!fileurl}   a file path turned into a file: link (C:\\x -> file:///C:/x, \\\\server\\share -> file://server/share)
	{1!attr}      HTML-escaped as protected markup, for other attributes (title="...", data-href="...")
	{1!r} {1!s} {1!a}   Python's repr / str / ascii, as text

The template's own text is treated as markup (never escaped, invisible to later rules), except for
whitespace; text values stay ordinary text, so later rules can still style them. Set html = true
if the template contains HTML tags, so the rest of the text is escaped on output.

Example, making links clickable:
	template = '<a href="{0!url}">{0}</a>'
"""

import html
import re
from urllib.parse import quote

from ..core import RuleError, markup_keeping_whitespace, regex_flags

# {{ | }} | {field!conversion:spec}
FIELD = re.compile(r"\{\{|\}\}|\{([^{}!:]*)(?:!(\w+))?(?::([^{}]*))?\}")

# Characters left as-is in link addresses: URL syntax, and anything already percent-encoded
URL_SAFE = ":/?#[]@!$&'()*+,;=%~"


def to_url(value):
	return html.escape(quote(value, safe=URL_SAFE), quote=True)


def to_file_url(value):
	"""Windows, UNC or POSIX path -> file: URL. Values already starting with file: are kept."""
	p = value.strip()
	if p.lower().startswith("file:"):
		return to_url(p)
	p = p.replace("\\", "/")
	if p.startswith("//"):                       # \\server\share\x -> file://server/share/x
		url = "file:" + quote(p, safe="/")
	elif re.match(r"^[A-Za-z]:/", p):            # C:\x -> file:///C:/x
		url = "file:///" + p[:2] + quote(p[2:], safe="/")
	elif p.startswith("/"):                      # /home/x -> file:///home/x
		url = "file://" + quote(p, safe="/")
	else:                                        # relative: leave it relative
		url = quote(p, safe="/")
	return html.escape(url, quote=True)


CONVERSIONS = {
	"url": to_url,
	"fileurl": to_file_url,
	"attr": lambda v: html.escape(v, quote=True),
}


def parse_template(template):
	"""Template -> list of ("literal", text) and ("field", name, conversion, spec)."""
	out, pos = [], 0

	def literal(text):
		if "{" in text or "}" in text:
			raise RuleError(f"unmatched brace in template: {template!r} (write {{{{ or }}}} for a literal brace)")
		if text:
			out.append(("literal", text))

	for m in FIELD.finditer(template):
		literal(template[pos:m.start()])
		tok = m.group(0)
		if tok in ("{{", "}}"):
			out.append(("literal", tok[0]))
		else:
			conv = m.group(2)
			if conv and conv not in CONVERSIONS and conv not in ("r", "s", "a"):
				raise RuleError(f"unknown conversion !{conv} (use !url, !fileurl, !attr, !r, !s or !a)")
			out.append(("field", m.group(1), conv, m.group(3)))
		pos = m.end()
	literal(template[pos:])
	return out


def _render(parts, match, vars_):
	"""Parsed template -> list of (is_markup, str) segments for one match."""
	segs = []
	for part in parts:
		if part[0] == "literal":
			# Whitespace in the template stays text, so later rules still see separate words and lines
			segs.extend(markup_keeping_whitespace(part[1]))
			continue
		_kind, field, conv, spec = part
		if field.isdigit():
			value = match.group(int(field))
		elif field in match.re.groupindex:
			value = match.group(field)
		elif field in vars_:
			value = vars_[field]
		else:
			raise RuleError(f"template field {{{field}}} is not a group in the regex or a variable")
		value = "" if value is None else value
		if conv == "r":
			value = repr(value)
		elif conv == "a":
			value = ascii(value)
		value = format(value, spec) if spec else str(value)
		if conv in CONVERSIONS:
			segs.append((True, CONVERSIONS[conv](value)))
		else:
			segs.append((False, value))
	return segs


def rule_template(doc, rule, ctx):
	vars_ = {**rule.get("vars", {}), **ctx.get("vars", {})}
	for pspec in rule.get("patterns", []):
		if "regex" not in pspec or "template" not in pspec:
			raise RuleError("each [[patterns]] entry needs regex and template")
		pat = re.compile(pspec["regex"], regex_flags(pspec))
		parts = parse_template(pspec["template"])
		text = doc.plain()
		edits = [(m.start(), m.end(), _render(parts, m, vars_))
			for m in pat.finditer(text) if m.end() > m.start()]
		doc.splice(edits)
	doc.html |= rule.get("html", False)

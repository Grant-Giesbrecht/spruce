"""`template` rule type: rewrite each regex match using a template.

	[[patterns]]
	regex = '^\\s*(\\w+):\\s+(.*)$'
	template = "- **{1}**: {2}"

Template fields: {0} whole match, {1} {2} ... numbered groups, {name} named groups, or any rule
variable ([vars] / -s). Python format specs work: {1:>8}, {1:.3}. Use {{ and }} for literal braces.

The template's own text is treated as markup (never escaped, invisible to later rules), except for
whitespace; the values filled in from the match stay ordinary text, so later rules can still style
them. Set html = true if the template contains HTML tags, so the rest of the text is escaped on output.
"""

import re
import string

from ..core import RuleError, markup_keeping_whitespace, regex_flags

_formatter = string.Formatter()


def _render(template, match, vars_):
	"""Template -> list of (is_markup, str) segments."""
	segs = []
	for literal, field, spec, conv in _formatter.parse(template):
		if literal:
			# Whitespace in the template stays text, so later rules still see separate words and lines
			segs.extend(markup_keeping_whitespace(literal))
		if field is None:
			continue
		if field.isdigit():
			value = match.group(int(field))
		elif field in match.re.groupindex:
			value = match.group(field)
		elif field in vars_:
			value = vars_[field]
		else:
			raise RuleError(f"template field {{{field}}} is not a group in the regex or a variable")
		value = "" if value is None else value
		if conv:
			value = _formatter.convert_field(value, conv)
		segs.append((False, format(value, spec) if spec else str(value)))
	return segs


def rule_template(doc, rule, ctx):
	vars_ = {**rule.get("vars", {}), **ctx.get("vars", {})}
	for pspec in rule.get("patterns", []):
		if "regex" not in pspec or "template" not in pspec:
			raise RuleError("each [[patterns]] entry needs regex and template")
		pat = re.compile(pspec["regex"], regex_flags(pspec))
		text = doc.plain()
		edits = [(m.start(), m.end(), _render(pspec["template"], m, vars_))
			for m in pat.finditer(text) if m.end() > m.start()]
		doc.splice(edits)
	doc.html |= rule.get("html", False)

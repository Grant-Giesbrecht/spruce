"""`lines` rule type: line-by-line operations, applied in this order:

	1. keep / drop       keep only lines matching any `keep` regex; remove lines matching any `drop` regex
	2. blank_lines       "keep" (default), "collapse" (runs of blank lines -> one) or "remove"
	3. head / tail       keep only the first / last N lines
	4. dedent            remove indentation common to all non-blank lines
	5. max_length        truncate longer lines, adding `ellipsis` (default "…")
	6. number            prefix lines with numbers: number_format ("{n:>3}  "), number_start, number_style
	7. [[styles]]        style whole lines: match = regex, style = color/CSS/table (first match wins)

Markup added by earlier rules is kept when its line is removed, so tags stay balanced; for the
cleanest results, run `lines` before rules that add markup.
"""

import os
import re

from ..core import RuleError, regex_flags, tag_pair


def _as_list(v):
	return [v] if isinstance(v, str) else list(v or [])


def split_lines(text):
	"""[(start, end, line_text)] for each line, end excluding the newline. A final newline does not
	start an extra (empty) line."""
	out, pos = [], 0
	parts = text.split("\n")
	if text.endswith("\n"):
		parts.pop()
	for p in parts:
		out.append((pos, pos + len(p), p))
		pos += len(p) + 1
	return out


def _compile(patterns, rule):
	flags = 0 if rule.get("case_sensitive", True) else re.IGNORECASE
	try:
		return [re.compile(p, flags) for p in _as_list(patterns)]
	except re.error as e:
		raise RuleError(f"bad regex: {e}")


def _drop_lines(doc, keep_flags):
	"""Remove the lines whose flag is False (with their newlines)."""
	text = doc.plain()
	lines = split_lines(text)
	edits = []
	n = len(lines)
	i = 0
	while i < n:
		if keep_flags[i]:
			i += 1
			continue
		j = i
		while j < n and not keep_flags[j]:
			j += 1
		start = lines[i][0]
		end = lines[j][0] if j < n else len(text)
		if j == n and not text.endswith("\n") and i > 0:
			start -= 1  # removing the last line: also remove the newline before it
		edits.append((start, end, []))
		i = j
	doc.splice(edits)


def rule_lines(doc, rule, ctx):
	keep = _compile(rule.get("keep"), rule)
	drop = _compile(rule.get("drop"), rule)
	blank = rule.get("blank_lines", "keep")
	if blank not in ("keep", "collapse", "remove"):
		raise RuleError("blank_lines must be keep, collapse or remove")

	# 1-3: decide which lines survive
	lines = split_lines(doc.plain())
	flags = []
	prev_blank = False
	for _a, _b, t in lines:
		ok = (not keep or any(p.search(t) for p in keep)) and not any(p.search(t) for p in drop)
		is_blank = not t.strip()
		if ok and is_blank and (blank == "remove" or (blank == "collapse" and prev_blank)):
			ok = False
		if ok:
			prev_blank = is_blank
		flags.append(ok)
	kept_idx = [i for i, f in enumerate(flags) if f]
	if "head" in rule:
		for i in kept_idx[int(rule["head"]):]:
			flags[i] = False
		kept_idx = kept_idx[:int(rule["head"])]
	if "tail" in rule:
		tail = int(rule["tail"])
		for i in kept_idx[:max(len(kept_idx) - tail, 0)]:
			flags[i] = False
	if not all(flags):
		_drop_lines(doc, flags)

	# 4: dedent
	if rule.get("dedent", False):
		lines = split_lines(doc.plain())
		indents = [re.match(r"[ \t]*", t).group(0) for _a, _b, t in lines if t.strip()]
		common = len(os.path.commonprefix(indents)) if indents else 0
		if common:
			edits = []
			for a, _b, t in lines:
				k = min(common, len(re.match(r"[ \t]*", t).group(0)))
				if k:
					edits.append((a, a + k, []))
			doc.splice(edits)

	# 5: truncate
	if "max_length" in rule:
		limit = int(rule["max_length"])
		ellipsis = rule.get("ellipsis", "…")
		edits = [(a + limit, b, [(False, ellipsis)]) for a, b, t in split_lines(doc.plain()) if len(t) > limit]
		doc.splice(edits)

	# 6: line numbers (as markup, so later rules don't match the digits)
	if rule.get("number", False):
		fmt = rule.get("number_format", "{n:>3}  ")
		start = int(rule.get("number_start", 1))
		style = rule.get("number_style")
		edits = []
		for i, (a, _b, _t) in enumerate(split_lines(doc.plain())):
			num = fmt.format(n=start + i)
			if style:
				open_m, close_m = tag_pair(style)
				num = f"{open_m}{num}{close_m}"
			edits.append((a, a, [(True, num)]))
		doc.splice(edits)
		if style:
			doc.html = True

	# 7: style whole lines
	styles = rule.get("styles", [])
	if styles:
		compiled = [(re.compile(s["match"], regex_flags(s, default_multiline=False)), s.get("style")) for s in styles]
		spans = []
		for a, b, t in split_lines(doc.plain()):
			for pat, style in compiled:
				if pat.search(t):
					if b > a and style:
						spans.append((a, b, *tag_pair(style)))
					break
		doc.wrap_spans(spans)
		doc.html |= rule.get("html", True)

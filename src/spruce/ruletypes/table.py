"""`table` rule type: turn delimited or column-aligned text into a Markdown or HTML table.

Settings:
	format = "auto"      auto | csv | tsv | columns (aligned text, eg. command output) | whitespace |
	                     markdown (pipe table)
	min_gap = 2          for columns: width of the blank gap (in every row) that separates columns
	delimiter = ","      for csv
	output = "markdown"  markdown | html
	header = true        first row is the header (or give the names with columns = ["a", "b"])
	align = "auto"       auto (right-align numeric columns) | left | right | center, or a list per column
	pretty = true        pad Markdown cells so the columns line up
	skip_lines = 0       ignore this many lines at the top (eg. a title)
	comment = ""         ignore lines starting with this prefix (eg. "#")

The whole text becomes the table, so run `table` before rules that add markup. Cell contents stay
text: later rules (keywords, regex, ...) can still style them.
"""

import csv
import re

from ..core import RuleError, markup_keeping_whitespace

NUMBER = re.compile(r"^[-+]?(\d[\d,_]*\.?\d*|\.\d+)([eE][-+]?\d+)?\s*%?$")


def column_slices(lines, min_gap):
	"""Split aligned text into columns at gaps that are blank in every line.

	Returns [(start, end)] character ranges; the last column runs to the end of each line.
	"""
	width = max(len(l) for l in lines)
	blank = [all(i >= len(l) or l[i] == " " for l in lines) for i in range(width)]
	slices, start, i = [], None, 0
	while i < width:
		if not blank[i]:
			if start is None:
				start = i
			i += 1
			continue
		j = i
		while j < width and blank[j]:
			j += 1
		if start is not None and (j - i >= min_gap or j == width):
			slices.append((start, i))
			start = None
		i = j
	if start is not None:
		slices.append((start, width))
	if slices:
		slices[-1] = (slices[-1][0], None)
	return slices


def parse_rows(text, rule):
	fmt = rule.get("format", "auto")
	lines = text.split("\n")[int(rule.get("skip_lines", 0)):]
	comment = rule.get("comment", "")
	lines = [l for l in lines if l.strip() and not (comment and l.lstrip().startswith(comment))]
	if not lines:
		return []

	if fmt == "auto":
		if any("\t" in l for l in lines):
			fmt = "tsv"
		elif all(l.lstrip().startswith("|") for l in lines):
			fmt = "markdown"
		elif all("," in l for l in lines) and len({len(r) for r in csv.reader(lines)}) == 1:
			fmt = "csv"
		elif len(column_slices(lines, int(rule.get("min_gap", 2)))) > 1:
			fmt = "columns"
		else:
			fmt = "whitespace"

	if fmt == "csv":
		return [[c.strip() for c in row] for row in csv.reader(lines, delimiter=rule.get("delimiter", ","))]
	if fmt == "tsv":
		return [[c.strip() for c in l.split("\t")] for l in lines]
	if fmt == "columns":
		slices = column_slices(lines, int(rule.get("min_gap", 2)))
		return [[l[a:b].strip() for a, b in slices] for l in lines]
	if fmt == "whitespace":
		return [l.split() for l in lines]
	if fmt == "markdown":
		rows = []
		for l in lines:
			cells = [c.strip() for c in re.split(r"(?<!\\)\|", l.strip().strip("|"))]
			if all(re.fullmatch(r":?-+:?", c) for c in cells if c):
				continue  # the |---|---| separator row
			rows.append([c.replace("\\|", "|") for c in cells])
		return rows
	raise RuleError(f"unknown table format '{fmt}'")


def column_aligns(header, body, rule, ncols):
	align = rule.get("align", "auto")
	if isinstance(align, list):
		return [(align[i] if i < len(align) else "left") for i in range(ncols)]
	if align != "auto":
		return [align] * ncols
	out = []
	for i in range(ncols):
		vals = [r[i] for r in body if r[i]]
		out.append("right" if vals and all(NUMBER.match(v) for v in vals) else "left")
	return out


def rule_table(doc, rule, ctx):
	if any(m for m, _s in doc.segs):
		raise RuleError("table must run before rules that add markup")
	rows = parse_rows(doc.plain(), rule)
	if not rows:
		return
	ncols = max(len(r) for r in rows)
	rows = [r + [""] * (ncols - len(r)) for r in rows]
	if "columns" in rule:
		header = list(rule["columns"]) + [""] * (ncols - len(rule["columns"]))
		body = rows
		ncols = max(ncols, len(rule["columns"]))
		header = header[:ncols]
		body = [r + [""] * (ncols - len(r)) for r in body]
	elif rule.get("header", True):
		header, body = rows[0], rows[1:]
	else:
		header, body = [""] * ncols, rows
	aligns = column_aligns(header, body, rule, ncols)
	for a in aligns:
		if a not in ("left", "right", "center"):
			raise RuleError(f"align must be left, right, center or auto (got '{a}')")

	segs = []
	output = rule.get("output", "markdown")
	if output == "markdown":
		pretty = rule.get("pretty", True)
		vlen = lambda t: len(t) + t.count("|")  # escaped pipes take two characters
		widths = [max(3, *(vlen(r[i]) for r in [header] + body)) if pretty else 3 for i in range(ncols)]

		def cell(text, i):
			pad = widths[i] - vlen(text) if pretty else 0
			left = pad if aligns[i] == "right" else pad // 2 if aligns[i] == "center" else 0
			out = [(True, " " * left)]
			for k, part in enumerate(text.split("|")):  # escape pipes inside cells
				if k:
					out.append((True, "\\|"))
				out.append((False, part))
			out.append((True, " " * (pad - left)))
			return out

		def row(cells):
			out = [(True, "|")]
			for i, c in enumerate(cells):
				out += [(True, " ")] + cell(c, i) + [(True, " |")]
			return out + [(True, "\n")]

		def sep(i):
			w = widths[i]
			if aligns[i] == "right":
				return "-" * (w - 1) + ":"
			if aligns[i] == "center":
				return ":" + "-" * (w - 2) + ":"
			return "-" * w

		segs += row(header)
		segs.append((True, "|" + "|".join(f" {sep(i)} " for i in range(ncols)) + "|\n"))
		for r in body:
			segs += row(r)
		segs[-1] = (True, "")  # no newline after the last row
	elif output == "html":
		def tr(cells, tag):
			out = [(True, "<tr>\n")]
			for i, c in enumerate(cells):
				style = f' style="text-align: {aligns[i]};"' if aligns[i] != "left" else ""
				out += [(True, f"  <{tag}{style}>"), (False, c), (True, f"</{tag}>\n")]
			return out + [(True, "</tr>\n")]
		segs.append((True, "<table>\n"))
		if any(header):
			segs += [(True, "<thead>\n")] + tr(header, "th") + [(True, "</thead>\n")]
		segs.append((True, "<tbody>\n"))
		for r in body:
			segs += tr(r, "td")
		segs += [(True, "</tbody>\n</table>")]
		doc.html = True
	else:
		raise RuleError(f"output must be markdown or html (got '{output}')")
	# Whitespace in the table structure stays text, so later rules see cells as separate words/lines
	doc.segs = [seg for m, s in segs if s for seg in (markup_keeping_whitespace(s) if m else [(m, s)])]


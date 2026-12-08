"""`ansi` rule type: turn terminal color codes (ANSI escape sequences) into styled HTML spans.

Settings:
	strip_only = false     true: just remove escape sequences, no HTML
	text_escapes = false   true: also accept escapes written out as text: \\x1b[  \\033[  \\e[  \\u001b[  ^[[
	[palette]              override the 16 basic colors, by name (red, bright_red, ...) or number ("0".."15")
"""

import re

from ..core import RuleError

ESC = chr(27)
BEL = chr(7)

# Any escape sequence. Group "sgr" is set for Select Graphic Rendition (colors and text styles):
# ESC [ params m. Everything else (cursor moves, erase, OSC window titles/hyperlinks, two-character
# escapes) is removed without being rendered.
ESCAPE = re.compile(
	re.escape(ESC) + r"\[(?:(?P<sgr>[0-9;:]*)m|[0-9;:?<=>]*[ -/]*[@-~])"
	+ "|" + re.escape(ESC) + r"\][^" + BEL + re.escape(ESC) + r"]*(?:" + BEL + "|" + re.escape(ESC) + r"\\)"
	+ "|" + re.escape(ESC) + r"[ -/]*[0-~]"  # eg. ESC c (reset), ESC 7, ESC ( B
)
TEXT_ESCAPE = re.compile(r"(?:\\x1[bB]|\\033|\\e|\\u001[bB]|\^\[)(?=\[)")

COLOR_NAMES = ["black", "red", "green", "yellow", "blue", "magenta", "cyan", "white"]

# Defaults close to VS Code's terminal: readable on light and dark backgrounds.
DEFAULT_PALETTE = [
	"#000000", "#cd3131", "#0dbc79", "#e5e510", "#2472c8", "#bc3fbc", "#11a8cd", "#e5e5e5",
	"#666666", "#f14c4c", "#23d18b", "#f5f543", "#3b8eea", "#d670d6", "#29b8db", "#ffffff",
]


def build_palette(overrides):
	pal = list(DEFAULT_PALETTE)
	for key, color in (overrides or {}).items():
		k = str(key).lower()
		if k.isdigit() and int(k) < 16:
			pal[int(k)] = color
		elif k in COLOR_NAMES:
			pal[COLOR_NAMES.index(k)] = color
		elif k.startswith("bright_") and k[7:] in COLOR_NAMES:
			pal[8 + COLOR_NAMES.index(k[7:])] = color
		else:
			raise RuleError(f"unknown palette entry '{key}' (use eg. red, bright_red, or 0-15)")
	return pal


def color_256(n, pal):
	if n < 16:
		return pal[n]
	if n < 232:
		n -= 16
		levels = [0, 95, 135, 175, 215, 255]
		r, g, b = levels[n // 36], levels[(n // 6) % 6], levels[n % 6]
		return f"#{r:02x}{g:02x}{b:02x}"
	v = 8 + 10 * (n - 232)
	return f"#{v:02x}{v:02x}{v:02x}"


class State:
	def __init__(self):
		self.reset()

	def reset(self):
		self.fg = self.bg = None
		self.bold = self.dim = self.italic = self.underline = self.strike = False

	def css(self):
		parts = []
		if self.fg:
			parts.append(f"color: {self.fg};")
		if self.bg:
			parts.append(f"background-color: {self.bg};")
		if self.bold:
			parts.append("font-weight: bold;")
		if self.dim:
			parts.append("opacity: 0.7;")
		if self.italic:
			parts.append("font-style: italic;")
		deco = [d for d, on in (("underline", self.underline), ("line-through", self.strike)) if on]
		if deco:
			parts.append(f"text-decoration: {' '.join(deco)};")
		return " ".join(parts)

	def apply(self, params, pal):
		codes = [int(c) if c.isdigit() else 0 for c in re.split(r"[;:]", params)] if params else [0]
		i = 0
		while i < len(codes):
			c = codes[i]
			if c == 0:
				self.reset()
			elif c == 1:
				self.bold = True
			elif c == 2:
				self.dim = True
			elif c == 3:
				self.italic = True
			elif c == 4:
				self.underline = True
			elif c == 9:
				self.strike = True
			elif c == 22:
				self.bold = self.dim = False
			elif c == 23:
				self.italic = False
			elif c == 24:
				self.underline = False
			elif c == 29:
				self.strike = False
			elif 30 <= c <= 37:
				self.fg = pal[c - 30]
			elif 90 <= c <= 97:
				self.fg = pal[c - 90 + 8]
			elif 40 <= c <= 47:
				self.bg = pal[c - 40]
			elif 100 <= c <= 107:
				self.bg = pal[c - 100 + 8]
			elif c == 39:
				self.fg = None
			elif c == 49:
				self.bg = None
			elif c in (38, 48) and i + 1 < len(codes):
				# Extended colors: 38;5;n (256-color) or 38;2;r;g;b (truecolor)
				color = None
				if codes[i + 1] == 5 and i + 2 < len(codes):
					color = color_256(codes[i + 2] % 256, pal)
					i += 2
				elif codes[i + 1] == 2 and i + 4 < len(codes):
					r, g, b = (min(v, 255) for v in codes[i + 2:i + 5])
					color = f"#{r:02x}{g:02x}{b:02x}"
					i += 4
				if c == 38:
					self.fg = color
				else:
					self.bg = color
			# Anything else (blink, inverse, fonts, ...) is ignored
			i += 1


def rule_ansi(doc, rule, ctx):
	strip_only = rule.get("strip_only", False)
	text_escapes = rule.get("text_escapes", False)
	pal = build_palette(rule.get("palette"))
	state = State()  # carries across text segments, like a terminal

	def convert(s):
		if text_escapes:
			s = TEXT_ESCAPE.sub(ESC, s)
		out = []
		pos = 0
		for m in list(ESCAPE.finditer(s)) + [None]:
			chunk = s[pos:m.start() if m else len(s)]
			if chunk:
				css = "" if strip_only else state.css()
				if css:
					out += [(True, f'<span style="{css}">'), (False, chunk), (True, "</span>")]
				else:
					out.append((False, chunk))
			if m:
				if m.group("sgr") is not None:
					state.apply(m.group("sgr"), pal)
				pos = m.end()
		return out

	doc.expand_text(convert)
	if not strip_only:
		doc.html |= rule.get("html", True)

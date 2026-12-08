"""`highlight` rule type: syntax-highlight source code with Pygments (pip install "spruce-text[highlight]").

Settings:
	language = "auto"    a Pygments language name (python, rust, json, bash, ...) or "auto" to guess.
	                     A `language` variable (-s language=rust, or a chain's vars) overrides it.
	style = "monokai"    any Pygments style: monokai, github-dark, one-dark, default, friendly, ...
	background = false   true: also apply the style's background color to highlighted tokens

Colors are written as inline styles, so the result works anywhere HTML is rendered, eg. Obsidian.
Combine with a `wrap` rule (or the built-in code_html chain) to put it in a <pre> block.
"""

from ..core import MissingDependency, RuleError


def _pygments():
	try:
		import pygments.lexers
		import pygments.styles
		import pygments.util
		return pygments
	except ImportError:
		raise MissingDependency('the highlight rule type needs Pygments: pip install "spruce-text[highlight]"')


def token_css(style_def, background):
	parts = []
	if style_def.get("color"):
		parts.append(f"color: #{style_def['color']};")
	if background and style_def.get("bgcolor"):
		parts.append(f"background-color: #{style_def['bgcolor']};")
	if style_def.get("bold"):
		parts.append("font-weight: bold;")
	if style_def.get("italic"):
		parts.append("font-style: italic;")
	if style_def.get("underline"):
		parts.append("text-decoration: underline;")
	return " ".join(parts)


def rule_highlight(doc, rule, ctx):
	pg = _pygments()
	text = doc.plain()
	language = ctx.get("vars", {}).get("language") or rule.get("language", "auto")
	opts = {"stripnl": False, "stripall": False, "ensurenl": False}
	try:
		if language == "auto":
			lexer = pg.lexers.guess_lexer(text, **opts)
		else:
			lexer = pg.lexers.get_lexer_by_name(language, **opts)
	except pg.util.ClassNotFound:
		raise RuleError(f"Pygments doesn't know the language '{language}'")
	try:
		style = pg.styles.get_style_by_name(rule.get("style", "monokai"))
	except pg.util.ClassNotFound:
		raise RuleError(f"unknown Pygments style '{rule.get('style')}' (see pygments.styles.get_all_styles())")
	background = rule.get("background", False)

	# Merge neighbouring tokens with the same look into one span; don't style whitespace.
	spans = []
	for index, ttype, value in lexer.get_tokens_unprocessed(text):
		css = token_css(style.style_for_token(ttype), background)
		if not css or not value:
			continue
		stripped = value.rstrip("\n")
		end = index + len(stripped)
		if not stripped.strip():
			continue
		if spans and spans[-1][2] == css and not text[spans[-1][1]:index].strip():
			if "\n" not in text[spans[-1][1]:index]:
				spans[-1][1] = end
				continue
		spans.append([index, end, css])
	doc.wrap_spans([(a, b, f'<span style="{css}">', "</span>") for a, b, css in spans])
	doc.html = True

"""Unit tests for the rule types added beyond the basics: ansi, lines, table, template, highlight, script,
plus the Doc.splice / Doc.expand_text editing helpers they rely on."""

import textwrap

import pytest

import spruce
from spruce import Doc
from spruce import registry

ESC = chr(27)
fmt = spruce.format_text


@pytest.fixture(autouse=True)
def isolated_rules(monkeypatch, tmp_path):
	monkeypatch.delenv("SPRUCE_RULES", raising=False)
	monkeypatch.delenv("SPRUCE_ALLOW_SCRIPTS", raising=False)
	monkeypatch.setattr(registry, "user_rules_dir", lambda: tmp_path / "user_rules")
	monkeypatch.chdir(tmp_path)


##############################################################################
# Doc.splice / Doc.expand_text
##############################################################################

class TestSplice:
	def test_replace_insert_delete(self):
		d = Doc("hello world")
		d.splice([(0, 5, [(False, "HI")]), (5, 5, [(True, "<b>")]), (6, 11, [])])
		assert d.segs == [(False, "HI"), (True, "<b>"), (False, " ")]

	def test_keeps_markup_inside_removed_range(self):
		d = Doc("abc")
		d.wrap_spans([(1, 2, "<i>", "</i>")])
		d.splice([(0, 3, [])])
		assert d.render() == "<i></i>"

	def test_insert_at_end_goes_before_trailing_markup(self):
		d = Doc("x")
		d.add_suffix("</pre>")
		d.splice([(1, 1, [(False, "!")])])
		assert d.render() == "x!</pre>"

	def test_insert_at_start_goes_after_leading_markup(self):
		d = Doc("x")
		d.add_prefix("<pre>")
		d.splice([(0, 0, [(True, "1 ")])])
		assert d.render() == "<pre>1 x"

	def test_ranges_across_segments(self):
		d = Doc("ab")
		d.add_prefix("<p>")
		d.segs = [(True, "<p>"), (False, "a"), (True, "<br>"), (False, "b")]
		d.splice([(0, 2, [(False, "Z")])])
		assert d.render() == "<p>Z<br>"

	def test_overlapping_edits_ignored(self):
		d = Doc("abcdef")
		d.splice([(0, 3, [(False, "1")]), (2, 4, [(False, "2")]), (4, 6, [(False, "3")])])
		assert d.render() == "1d3"

	def test_empty_doc(self):
		d = Doc("")
		d.splice([(0, 0, [(False, "x")])])
		assert d.render() == "x"

	def test_expand_text(self):
		d = Doc("a")
		d.add_prefix("<p>")
		d.expand_text(lambda s: [(True, "<b>"), (False, s.upper()), (True, "</b>")])
		assert d.render() == "<p><b>A</b>"


##############################################################################
# ansi
##############################################################################

class TestAnsi:
	def test_basic_colors_and_reset(self):
		out = fmt(f"{ESC}[31mred{ESC}[0m plain", [{"type": "ansi"}])
		assert out == '<span style="color: #cd3131;">red</span> plain'

	def test_bright_background_bold_italic_underline(self):
		out = fmt(f"{ESC}[1;3;4;92;44mx{ESC}[22;23;24;39;49my", [{"type": "ansi"}])
		assert out == ('<span style="color: #23d18b; background-color: #2472c8; font-weight: bold; '
			'font-style: italic; text-decoration: underline;">x</span>y')

	def test_256_and_truecolor(self):
		out = fmt(f"{ESC}[38;5;196ma{ESC}[38;5;244mb{ESC}[48;2;1;2;3mc", [{"type": "ansi"}])
		assert out == ('<span style="color: #ff0000;">a</span><span style="color: #808080;">b</span>'
			'<span style="color: #808080; background-color: #010203;">c</span>')

	def test_state_carries_across_text_and_escapes_html(self):
		out = fmt(f"{ESC}[32m<a>\n<b>{ESC}[m", [{"type": "ansi"}])
		assert out == '<span style="color: #0dbc79;">&lt;a&gt;\n&lt;b&gt;</span>'

	def test_other_escapes_removed(self):
		raw = f"a{ESC}[2K{ESC}[1A{ESC}]0;title{chr(7)}{ESC}]8;;http://x{ESC}\\b{ESC}c{ESC}7{ESC}(B"
		assert fmt(raw, [{"type": "ansi"}]) == "ab"

	def test_strip_only_is_plain_text(self):
		assert fmt(f"{ESC}[31m<x>{ESC}[0m", [{"type": "ansi", "strip_only": True}]) == "<x>"

	def test_text_escapes(self):
		raw = r"\x1b[31ma\033[0m \e[32mb^[[0m"
		out = fmt(raw, [{"type": "ansi", "text_escapes": True}])
		assert out == '<span style="color: #cd3131;">a</span> <span style="color: #0dbc79;">b</span>'
		assert fmt(raw, [{"type": "ansi"}]) == raw.replace("<", "&lt;")  # off by default

	def test_palette_override(self):
		rule = {"type": "ansi", "palette": {"red": "#111111", "bright_red": "#222222", "2": "#333333"}}
		out = fmt(f"{ESC}[31ma{ESC}[91mb{ESC}[32mc", [rule])
		assert out == ('<span style="color: #111111;">a</span><span style="color: #222222;">b</span>'
			'<span style="color: #333333;">c</span>')

	def test_bad_palette(self):
		with pytest.raises(spruce.RuleError, match="palette"):
			fmt("x", [{"type": "ansi", "palette": {"purple": "#000"}}])

	def test_then_console_html(self):
		out = fmt(f"{ESC}[33mw{ESC}[0m\n", ["console_ansi_html"], {"title": "T"})
		assert '<summary style="color: #9e9e9e;">T</summary>' in out
		assert '<span style="color: #e5e510;">w</span></pre>' in out


##############################################################################
# lines
##############################################################################

class TestLines:
	def test_keep_and_drop(self):
		text = "INFO a\nERROR b\nWARN c\nERROR debug\n"
		assert fmt(text, [{"type": "lines", "keep": ["ERROR", "WARN"], "drop": "debug"}]) == "ERROR b\nWARN c\n"

	def test_case_insensitive(self):
		assert fmt("Error\nok\n", [{"type": "lines", "keep": "error", "case_sensitive": False}]) == "Error\n"

	def test_drop_last_line_without_newline(self):
		assert fmt("a\nb\nX", [{"type": "lines", "drop": "X"}]) == "a\nb"
		assert fmt("X\nX", [{"type": "lines", "drop": "X"}]) == ""

	@pytest.mark.parametrize("mode, expected", [
		("keep", "a\n\n\n b\n  \nc\n"),
		("collapse", "a\n\n b\n  \nc\n"),
		("remove", "a\n b\nc\n"),
	])
	def test_blank_lines(self, mode, expected):
		assert fmt("a\n\n\n b\n  \nc\n", [{"type": "lines", "blank_lines": mode}]) == expected

	def test_head_tail(self):
		text = "".join(f"{i}\n" for i in range(1, 11))
		assert fmt(text, [{"type": "lines", "head": 3}]) == "1\n2\n3\n"
		assert fmt(text, [{"type": "lines", "tail": 2}]) == "9\n10\n"
		assert fmt(text, [{"type": "lines", "head": 5, "tail": 2}]) == "4\n5\n"

	def test_dedent_ignores_blank_lines(self):
		text = "    a\n\n      b\n  \n    c"
		assert fmt(text, [{"type": "lines", "dedent": True}]) == "a\n\n  b\n\nc"

	def test_truncate(self):
		assert fmt("abcdefgh\nabc", [{"type": "lines", "max_length": 4, "ellipsis": "~"}]) == "abcd~\nabc"

	def test_number(self):
		rule = {"type": "lines", "number": True, "number_format": "{n:02d}| ", "number_start": 9}
		assert fmt("a\n\nb\n", [rule]) == "09| a\n10| \n11| b\n"

	def test_numbers_are_markup(self):
		# keywords later in the chain must not color the digits
		out = fmt("x 1\n", [{"type": "lines", "number": True}, {"type": "keywords", "keywords": {"1": "red"}}])
		assert out == '  1  x <span style="color: red;">1</span>\n'

	def test_number_style(self):
		out = fmt("a", [{"type": "lines", "number": True, "number_format": "{n} ", "number_style": "gray"}])
		assert out == '<span style="color: gray;">1 </span>a'

	def test_line_styles_first_match_wins(self):
		rule = {"type": "lines", "styles": [{"match": "ERR", "style": "red"}, {"match": ".", "style": "gray"}]}
		assert fmt("ERR <x>\nok\n", [rule]) == ('<span style="color: red;">ERR &lt;x&gt;</span>\n'
			'<span style="color: gray;">ok</span>\n')

	def test_dropped_line_markup_is_kept(self):
		out = fmt("a\nb\n", [{"type": "wrap", "prefix": "<pre>", "suffix": "</pre>", "strip": False},
			{"type": "lines", "drop": "a"}])
		assert out == "<pre>b\n</pre>"

	def test_bad_blank_lines(self):
		with pytest.raises(spruce.RuleError, match="blank_lines"):
			fmt("x", [{"type": "lines", "blank_lines": "squash"}])


##############################################################################
# table
##############################################################################

class TestTable:
	def test_csv_to_markdown_with_quoted_commas_and_pipes(self):
		out = fmt('name,note\n"Smith, J",a|b\n', [{"type": "table"}])
		assert out == textwrap.dedent("""\
			| name     | note |
			| -------- | ---- |
			| Smith, J | a\\|b |""")

	def test_tsv_html_escapes_cells(self):
		out = fmt("a\tb\n<1>\t2\n", [{"type": "table", "output": "html"}])
		assert '<tr>\n  <td>&lt;1&gt;</td>\n  <td style="text-align: right;">2</td>\n</tr>' in out

	def test_aligned_columns_with_spaces_inside_values(self):
		text = "NAME    SIZE     WHEN\na.png   91 KB    2 days ago\nb       3 MB     now\n"
		rows = [["NAME", "SIZE", "WHEN"], ["a.png", "91 KB", "2 days ago"], ["b", "3 MB", "now"]]
		from spruce.ruletypes.table import parse_rows
		assert parse_rows(text, {}) == rows

	def test_whitespace_format(self):
		from spruce.ruletypes.table import parse_rows
		assert parse_rows("a b c\n1 2 3", {"format": "whitespace"}) == [["a", "b", "c"], ["1", "2", "3"]]

	def test_markdown_input_to_html(self):
		out = fmt("| a | b |\n|:--|--:|\n| 1 | x |", [{"type": "table", "output": "html", "align": "left"}])
		assert out == ("<table>\n<thead>\n<tr>\n  <th>a</th>\n  <th>b</th>\n</tr>\n</thead>\n<tbody>\n"
			"<tr>\n  <td>1</td>\n  <td>x</td>\n</tr>\n</tbody>\n</table>")

	def test_ragged_rows_padded_and_columns_option(self):
		out = fmt("1,2,3\n4\n", [{"type": "table", "format": "csv", "columns": ["a", "b", "c"], "align": "left", "pretty": False}])
		assert out == "| a | b | c |\n| --- | --- | --- |\n| 1 | 2 | 3 |\n| 4 |  |  |"

	def test_no_header(self):
		out = fmt("1,2\n", [{"type": "table", "header": False, "output": "html"}])
		assert "<thead>" not in out and '<td style="text-align: right;">1</td>' in out

	def test_center_align_and_skip_comment(self):
		text = "title line\n# comment\nk,v\na,b\n"
		out = fmt(text, [{"type": "table", "skip_lines": 1, "comment": "#", "align": "center"}])
		assert out == "|  k  |  v  |\n| :-: | :-: |\n|  a  |  b  |"

	def test_cells_stay_text_for_later_rules(self):
		out = fmt("s\nERROR\n", [{"type": "table"}, {"type": "keywords", "keywords": {"ERROR": "red"}}])
		assert '<span style="color: red;">ERROR</span>' in out

	def test_must_run_before_markup(self):
		with pytest.raises(spruce.RuleError, match="before rules that add markup"):
			fmt("a,b", [{"type": "wrap", "prefix": "<p>"}, {"type": "table"}])

	def test_bad_options(self):
		with pytest.raises(spruce.RuleError, match="output"):
			fmt("a,b\n1,2", [{"type": "table", "output": "latex"}])
		with pytest.raises(spruce.RuleError, match="format"):
			fmt("a,b\n1,2", [{"type": "table", "format": "xml"}])
		with pytest.raises(spruce.RuleError, match="align"):
			fmt("a,b\n1,2", [{"type": "table", "align": "middle"}])

	def test_empty_input(self):
		assert fmt("\n\n", [{"type": "table"}]) == "\n\n"


##############################################################################
# template
##############################################################################

class TestTemplate:
	def test_groups_named_vars_and_specs(self):
		rule = {"type": "template", "vars": {"unit": "KB"},
			"patterns": [{"regex": r"(?P<name>\w+)=(\d+)", "template": "{name}: {2:>4} {unit} [{0}]"}]}
		assert fmt("a=7", [rule]) == "a:    7 KB [a=7]"
		assert fmt("a=7", [rule], {"unit": "MB"}) == "a:    7 MB [a=7]"

	def test_literal_braces_and_optional_group(self):
		rule = {"type": "template", "patterns": [{"regex": r"(a)(b)?", "template": "{{{1}{2}}}"}]}
		assert fmt("a ab", [rule]) == "{a} {ab}"

	def test_template_text_is_markup_values_are_text(self):
		rule = {"type": "template", "html": True, "patterns": [{"regex": r"(\w+)", "template": "<b>{1}</b>"}]}
		out = fmt("x<y", [rule, {"type": "keywords", "keywords": {"b": "red", "x": "blue"}}])
		assert out == '<b><span style="color: blue;">x</span></b>&lt;<b>y</b>'

	def test_markdown_template_not_escaped(self):
		rule = {"type": "template", "patterns": [{"regex": r"^(\w+): (.*)$", "template": "- **{1}**: {2}"}]}
		assert fmt("k: <v>", [rule]) == "- **k**: <v>"

	def test_multiple_patterns_in_order(self):
		rule = {"type": "template", "patterns": [
			{"regex": "a", "template": "b"},
			{"regex": "b", "template": "[{0}]"},
		]}
		assert fmt("ab", [rule]) == "b[b]"

	def test_unknown_field(self):
		with pytest.raises(spruce.RuleError, match="nope"):
			fmt("a", [{"type": "template", "patterns": [{"regex": "a", "template": "{nope}"}]}])

	def test_missing_keys(self):
		with pytest.raises(spruce.RuleError, match="regex and template"):
			fmt("a", [{"type": "template", "patterns": [{"regex": "a"}]}])


##############################################################################
# highlight
##############################################################################

class TestHighlight:
	def test_python_monokai(self):
		pytest.importorskip("pygments")
		out = fmt("def f():\n    return 'x'  # c\n", [{"type": "highlight", "language": "python"}])
		assert '<span style="color: #66d9ef;">def</span>' in out
		assert '<span style="color: #e6db74;">&#x27;x&#x27;</span>' in out or "<span style=\"color: #e6db74;\">'x'</span>" in out
		assert out.endswith("\n")
		assert spruce.format_text(out, [{"type": "ansi", "strip_only": True}])  # still a string

	def test_text_and_newlines_unchanged(self):
		pytest.importorskip("pygments")
		import re
		src = "\n\nx = {'a': [1, 2]}\n\n\n"
		out = fmt(src, [{"type": "highlight", "language": "python"}])
		assert re.sub(r"<[^>]+>", "", out).replace("&#x27;", "'") == src

	def test_language_variable_and_style(self):
		pytest.importorskip("pygments")
		out = fmt("fn main() {}", [{"type": "highlight", "language": "python", "style": "default"}], {"language": "rust"})
		assert 'font-weight: bold;">fn</span>' in out  # rust keyword, bold in the default style

	def test_markup_escaping_of_code(self):
		pytest.importorskip("pygments")
		out = fmt("<div>", [{"type": "highlight", "language": "html"}])
		assert "&lt;" in out and "<div>" not in out

	def test_unknown_language_and_style(self):
		pytest.importorskip("pygments")
		with pytest.raises(spruce.RuleError, match="language"):
			fmt("x", [{"type": "highlight", "language": "klingon"}])
		with pytest.raises(spruce.RuleError, match="style"):
			fmt("x", [{"type": "highlight", "language": "python", "style": "nope"}])

	def test_missing_pygments(self, monkeypatch):
		import builtins
		real_import = builtins.__import__

		def fake_import(name, *args, **kwargs):
			if name.startswith("pygments"):
				raise ImportError(name)
			return real_import(name, *args, **kwargs)
		monkeypatch.setattr(builtins, "__import__", fake_import)
		with pytest.raises(spruce.MissingDependency, match="spruce-text\\[highlight\\]"):
			fmt("x", [{"type": "highlight", "language": "python"}])


##############################################################################
# script
##############################################################################

SCRIPT = '''
def transform(text, vars):
	return text.replace("cat", vars.get("animal", "dog"))

def to_html(text, vars):
	return "<i>" + text + "</i>"

def edit_doc(doc, vars):
	doc.wrap_spans([(0, 1, "<b>", "</b>")])
	doc.html = True

def broken(text, vars):
	raise ValueError("nope")

def wrong_type(text, vars):
	return 3
'''


@pytest.fixture
def script_rule(tmp_path):
	d = tmp_path / "user_rules"
	d.mkdir(exist_ok=True)
	(d / "my_script.py").write_text(SCRIPT)

	def make(name="s", **settings):
		lines = ['type = "script"', 'file = "my_script.py"'] + [f"{k} = {v!r}".replace("'", '"') for k, v in settings.items()]
		(d / f"{name}.toml").write_text("\n".join(lines) + "\n")
		return name
	return make


class TestScript:
	def test_disabled_by_default(self, script_rule):
		with pytest.raises(spruce.RuleError, match="--allow-scripts"):
			fmt("cat", [script_rule()])

	def test_text_api_with_vars(self, script_rule):
		assert fmt("a cat", [script_rule()], allow_scripts=True) == "a dog"
		assert fmt("a cat", [script_rule()], {"animal": "cow"}, allow_scripts=True) == "a cow"

	def test_env_var_enables(self, script_rule, monkeypatch):
		monkeypatch.setenv("SPRUCE_ALLOW_SCRIPTS", "1")
		assert fmt("cat", [script_rule()]) == "dog"

	def test_called_per_text_run_markup_untouched(self, script_rule):
		out = fmt("cat", [{"type": "wrap", "prefix": "<cat>"}, script_rule()], allow_scripts=True)
		assert out == "<cat>dog"

	def test_returns_html(self, script_rule):
		assert fmt("a<b", [script_rule(function="to_html", returns="html")], allow_scripts=True) == "<i>a<b</i>"

	def test_text_output_escaped_in_html(self, script_rule):
		out = fmt("<cat>", [script_rule(), {"type": "wrap", "prefix": "<p>"}], allow_scripts=True)
		assert out == "<p>&lt;dog&gt;"

	def test_doc_api(self, script_rule):
		assert fmt("ab<", [script_rule(function="edit_doc", api="doc")], allow_scripts=True) == "<b>a</b>b&lt;"

	def test_module(self, tmp_path, monkeypatch):
		(tmp_path / "my_spruce_mod.py").write_text("def transform(t, v):\n\treturn t[::-1]\n")
		monkeypatch.syspath_prepend(str(tmp_path))
		assert fmt("abc", [{"type": "script", "module": "my_spruce_mod"}], allow_scripts=True) == "cba"

	def test_errors(self, script_rule):
		with pytest.raises(spruce.RuleError, match="ValueError: nope"):
			fmt("x", [script_rule(function="broken")], allow_scripts=True)
		with pytest.raises(spruce.RuleError, match="returned int"):
			fmt("x", [script_rule(function="wrong_type")], allow_scripts=True)
		with pytest.raises(spruce.RuleError, match="no function"):
			fmt("x", [script_rule(function="missing")], allow_scripts=True)
		with pytest.raises(spruce.RuleError, match="not found"):
			fmt("x", [{"type": "script", "file": "nope.py"}], allow_scripts=True)
		with pytest.raises(spruce.RuleError, match="file. or .module"):
			fmt("x", [{"type": "script"}], allow_scripts=True)
		with pytest.raises(spruce.RuleError, match="api"):
			fmt("x", [script_rule(api="stream")], allow_scripts=True)

	def test_cli_flag_and_new_creates_py(self, tmp_path, capsys):
		from spruce.cli import main
		assert main(["--new", "conv", "--type", "script"]) == 0
		assert (tmp_path / "user_rules" / "conv.py").is_file()
		src = tmp_path / "in.txt"
		src.write_text("size: 2048 bytes")
		capsys.readouterr()
		assert main(["conv", "-i", str(src)]) == 2  # blocked without the flag
		assert main(["conv", "-i", str(src), "--allow-scripts"]) == 0
		assert capsys.readouterr().out == "size: 2.0 KB\n"


##############################################################################
# Regressions
##############################################################################

def test_protect_blank_lines_judges_whole_lines():
	# Text that resumes after a tag (here, a closing span) is not a new blank line
	out = fmt(f"{ESC}[33mw{ESC}[0m x\n\ny", [{"type": "ansi"}, "console_html"])
	nbsp = chr(0xA0)
	assert f'<span style="color: #e5e510;">w</span> x\n{nbsp}\ny</pre>' in out
	assert out.count(nbsp) == 1


def test_generated_whitespace_keeps_words_apart():
	# Table and template structure must not glue neighbouring words together for later rules.
	# (A template's literal words are markup, so later rules see "a  OK", not "a is OK".)
	out = fmt("s\nERROR\n", [{"type": "table"}, {"type": "keywords", "keywords": {"ERROR": "red"}}])
	assert '<span style="color: red;">ERROR</span>' in out
	rule = {"type": "template", "patterns": [{"regex": r"(\w+)=(\w+)", "template": "{1} is {2}"}]}
	out = fmt("a=OK", [rule, {"type": "regex", "patterns": [{"regex": r"^\w+\s+(\w+)$", "styles": ["green"]}]}])
	assert out == 'a is <span style="color: green;">OK</span>'


def test_missing_dependency_survives_chains(monkeypatch, tmp_path):
	# check_examples / --test rely on the error type to report a skip rather than a failure
	from spruce.ruletypes import highlight
	
	def no_pygments():
		raise spruce.MissingDependency("needs Pygments")
	monkeypatch.setattr(highlight, "_pygments", no_pygments)
	d = tmp_path / "user_rules"
	d.mkdir()
	(d / "hl.toml").write_text('type = "chain"\nrules = ["highlight_code"]\n[[examples]]\ninput = "x"\noutput = "x"\n')
	with pytest.raises(spruce.MissingDependency):
		fmt("x", ["hl"])
	assert spruce.check_examples("hl") == [(1, None, "x", "hl: highlight_code: needs Pygments")]


##############################################################################
# template conversions and autolinking
##############################################################################

class TestTemplateConversions:
	def test_url_is_protected_markup(self):
		rule = {"type": "template", "html": True, "patterns": [{"regex": r"\S+://\S+", "template": '<a href="{0!url}">{0}</a>'}]}
		# A later rule matching inside the address only touches the visible text, never the href
		out = fmt("go x://a/x b", [rule, {"type": "keywords", "keywords": {"x": "red"}}])
		assert out == 'go <a href="x://a/x"><span style="color: red;">x</span>://a/<span style="color: red;">x</span></a> b'
	
	def test_url_escaping(self):
		from spruce.ruletypes.template import to_url
		assert to_url('https://a.com/p q?x=1&y="2"#f') == "https://a.com/p%20q?x=1&amp;y=%222%22#f"
		assert to_url("https://a.com/%20done") == "https://a.com/%20done"  # already encoded: unchanged
		assert to_url("javascript:alert(1)") == "javascript:alert(1)"  # escaping only; see autolink's scheme regex
	
	@pytest.mark.parametrize("path, url", [
		(r"\\server\share\a b.txt", "file://server/share/a%20b.txt"),
		(r"C:\Users\me\x.txt", "file:///C:/Users/me/x.txt"),
		("/home/me/a b", "file:///home/me/a%20b"),
		("rel/x y", "rel/x%20y"),
		("file:///already/ok", "file:///already/ok"),
	])
	def test_file_url(self, path, url):
		from spruce.ruletypes.template import to_file_url
		assert to_file_url(path) == url
	
	def test_attr(self):
		rule = {"type": "template", "html": True, "patterns": [{"regex": r"\w+", "template": '<i title="{0!attr}">.</i>'}]}
		assert fmt("ab", [rule]) == '<i title="ab">.</i>'
		rule["patterns"][0]["regex"] = r'"\w+"'
		assert fmt('"ab"', [rule]) == '<i title="&quot;ab&quot;">.</i>'
	
	def test_python_conversions_and_spec(self):
		rule = {"type": "template", "patterns": [{"regex": r"\w+", "template": "{0!r:>6}"}]}
		assert fmt("ab", [rule]) == "  'ab'"
	
	def test_bad_conversion_and_braces(self):
		with pytest.raises(spruce.RuleError, match="unknown conversion"):
			fmt("a", [{"type": "template", "patterns": [{"regex": "a", "template": "{0!link}"}]}])
		with pytest.raises(spruce.RuleError, match="unmatched brace"):
			fmt("a", [{"type": "template", "patterns": [{"regex": "a", "template": "x { {0}"}]}])


class TestAutolink:
	def test_any_scheme_and_trailing_punctuation(self):
		out = fmt("(see https://a.com/x), ftp://h/f; nebula://u@h/p~1.", ["autolink"])
		assert out == ('(see <a href="https://a.com/x">https://a.com/x</a>), '
			'<a href="ftp://h/f">ftp://h/f</a>; <a href="nebula://u@h/p~1">nebula://u@h/p~1</a>.')
	
	def test_not_a_url(self):
		for text in ["a://", "x :// y", "3://x"]:
			assert "<a " not in fmt(text, ["autolink"])
	
	def test_wikilinks(self):
		out = fmt("[[A B|c]] and [[D]]", ["autolink"])
		assert out == ('<a class="internal-link" data-href="A B" href="A%20B">c</a> and '
			'<a class="internal-link" data-href="D" href="D">D</a>')
	
	def test_escapes_surrounding_text(self):
		assert fmt("<b> https://a.com", ["autolink"]) == '&lt;b&gt; <a href="https://a.com">https://a.com</a>'
	
	def test_real_nebula_log(self):
		log = ("saved run_042.graf\n"
			"  uri:        nebula://user@example.com/project~1/S-00-0001/run_042.graf\n"
			r"  path:       \\fileserver.example.org\share\data\run_042.graf" "\n"
			"  session:    S-00-0001 \u2014 (no description)\n")
		out = fmt(log, ["console_html", "autolink", {"type": "regex", "patterns": [{"regex": r"^(saved) (\S.*?)[ \t]*$", "styles": ["#4caf50", "#00bcd4"]}]}])
		uri = "nebula://user@example.com/project~1/S-00-0001/run_042.graf"
		assert f'uri:        <a href="{uri}">{uri}</a>\n' in out
		assert '<span style="color: #00bcd4;">run_042.graf</span>' in out
		assert r"\\fileserver.example.org\share" in out and "file:" not in out  # paths are left alone by autolink
	
	def test_paths(self):
		out = fmt(r"at \\srv\share\a.graf, C:\x\y.txt; not\a\path", ["autolink_paths"])
		assert out == (r'at <a href="file://srv/share/a.graf">\\srv\share\a.graf</a>, '
			r'<a href="file:///C:/x/y.txt">C:\x\y.txt</a>; not\a\path')

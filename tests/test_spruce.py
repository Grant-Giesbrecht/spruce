from pathlib import Path

import pytest

import spruce
from spruce import registry

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_RULES = ROOT / "examples" / "rules"


@pytest.fixture(autouse=True)
def isolated_rules(monkeypatch, tmp_path):
	"""Only builtin rules + examples/rules: ignore the developer's personal and project rules."""
	monkeypatch.setenv("SPRUCE_RULES", str(EXAMPLE_RULES))
	monkeypatch.setattr(registry, "user_rules_dir", lambda: tmp_path / "user_rules")
	monkeypatch.chdir(tmp_path)


def rule_names():
	dirs = [EXAMPLE_RULES, Path(str(registry.builtin_rules_dir()))]  # works for source and installed copies
	return sorted(p.stem for d in dirs for p in d.glob("*.toml"))


@pytest.mark.parametrize("name", rule_names())
def test_rule_examples(name):
	"""Every shipped rule loads, and its [[examples]] pass. Contributed rules are checked automatically."""
	results = spruce.check_examples(name)
	assert results, f"{name} has no [[examples]]; please add at least one"
	for i, ok, expected, actual in results:
		if ok is None:
			pytest.skip(actual)  # optional dependency missing
		assert actual == expected, f"{name} example #{i}"


@pytest.mark.parametrize("rtype", sorted(spruce.RULE_TYPES))
def test_templates_load_and_pass(rtype, tmp_path):
	"""`spruce --new` templates are valid rules whose own examples pass."""
	from spruce.cli import main
	assert main(["--new", f"tmpl_{rtype}", "--type", rtype]) == 0
	results = spruce.check_examples(f"tmpl_{rtype}", allow_scripts=True)
	assert results, f"the {rtype} template has no [[examples]]"
	for i, ok, expected, actual in results:
		if ok is None:
			pytest.skip(actual)
		assert actual == expected, f"{rtype} template example #{i}"


def test_later_rules_ignore_earlier_markup():
	# 'summary' appears in the wrapper's markup, but only the text should be highlighted
	out = spruce.format_text("summary line", [
		{"type": "wrap", "prefix": "<summary>", "suffix": "</summary>"},
		{"type": "keywords", "keywords": {"summary": "red"}},
	])
	assert out == '<summary><span style="color: red;">summary</span> line</summary>'


def test_anchor_sees_original_text():
	out = spruce.format_text("saved x", [
		{"type": "wrap", "prefix": "<pre>"},
		{"type": "regex", "patterns": [{"regex": "^(saved)", "styles": ["green"]}]},
	])
	assert out == '<pre><span style="color: green;">saved</span> x'


def test_nested_spans():
	out = spruce.format_text("ab", [
		{"type": "regex", "patterns": [{"regex": "ab", "style": "red"}]},
		{"type": "regex", "patterns": [{"regex": "a", "style": "blue"}]},
	])
	assert out == '<span style="color: red;"><span style="color: blue;">a</span>b</span>'


def test_html_escaping_only_when_html():
	assert spruce.format_text("a<b", ["upper"]) == "A<B"
	assert spruce.format_text("a<b", [{"type": "wrap", "prefix": "<p>"}]) == "<p>a&lt;b"


def test_chain_loop_detected(tmp_path):
	d = tmp_path / "user_rules"
	d.mkdir()
	(d / "loop.toml").write_text('type = "chain"\nrules = ["loop"]\n')
	with pytest.raises(spruce.RuleError, match="loops"):
		spruce.format_text("x", ["loop"])


WRAP = {"type": "wrap", "html": False, "prefix": "[{t}]", "vars": {"t": "rule default"}}


@pytest.mark.parametrize("chain, cli_vars, expected", [
	({"rules": [WRAP]}, {}, "[rule default]x"),
	({"rules": [WRAP], "vars": {"t": "chain"}}, {}, "[chain]x"),
	({"rules": [{"rule": "w", "vars": {"t": "step"}}], "vars": {"t": "chain"}}, {}, "[step]x"),
	({"rules": [{"rule": "w", "vars": {"t": "step"}}], "vars": {"t": "chain"}}, {"t": "cli"}, "[cli]x"),
])
def test_chain_var_precedence(chain, cli_vars, expected, tmp_path):
	d = tmp_path / "user_rules"
	d.mkdir(exist_ok=True)
	(d / "w.toml").write_text('type = "wrap"\nhtml = false\nprefix = "[{t}]"\n[vars]\nt = "rule default"\n')
	assert spruce.format_text("x", [{"type": "chain", **chain}], cli_vars) == expected


def test_outer_chain_overrides_inner(tmp_path):
	d = tmp_path / "user_rules"
	d.mkdir()
	(d / "inner.toml").write_text('type = "chain"\nrules = [{ rule = "code_fence", vars = { lang = "inner" } }]\n')
	outer = {"type": "chain", "rules": [{"rule": "inner", "vars": {"lang": "outer"}}]}
	assert spruce.format_text("x", [outer]).startswith("```outer")


def test_chain_vars_do_not_leak_to_later_rules():
	out = spruce.format_text("x", [
		{"type": "chain", "rules": ["code_fence"], "vars": {"lang": "python"}},
		"code_fence",
	])
	assert out == "```text\n```python\nx\n```\n```"


def test_unknown_rule():
	with pytest.raises(spruce.RuleError, match="no rule named"):
		spruce.format_text("x", ["does_not_exist"])

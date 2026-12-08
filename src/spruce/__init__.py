"""spruce - spruce up plain text with sequential formatting rules.

Python API:
	>>> import spruce
	>>> spruce.format_text("hello big world", ["pascal_case"])
	'HelloBigWorld'
	>>> spruce.format_text("x ERROR", [{"type": "keywords", "keywords": {"ERROR": "red"}}])
	'x <span style="color: red;">ERROR</span>'
"""

from .core import Doc, MissingDependency, RuleError, RULE_TYPES, apply_rule
from . import registry

__version__ = "0.1.0.dev1"
__all__ = ["format_text", "check_examples", "Doc", "RuleError", "MissingDependency", "RULE_TYPES", "__version__"]

BOM = chr(0xFEFF)


def format_text(text, rules, vars=None, allow_scripts=False):
	"""Apply rules (names, paths to .toml files, or rule dicts) to text, in order.

	vars:          values for rule variables, like -s on the command line
	allow_scripts: let `script` rules run their Python code (off by default)
	"""
	doc = Doc(text.lstrip(BOM).replace("\r\n", "\n"))
	ctx = {"vars": dict(vars or {}), "resolve": registry.resolve, "stack": [], "allow_scripts": allow_scripts}
	for rule in rules:
		apply_rule(doc, rule, ctx)
	return doc.render()


def check_examples(rule_name, allow_scripts=False):
	"""Run the [[examples]] embedded in a rule file.

	Returns a list of (index, passed, expected, actual). passed is None when the example was skipped
	because an optional dependency is missing (actual then says which). An example looks like:
		[[examples]]
		input = "hello world"
		output = "HELLO WORLD"
		vars = { title = "x" }     # optional
	"""
	_key, rule = registry.resolve(rule_name)
	results = []
	for i, ex in enumerate(rule.get("examples", []), 1):
		try:
			actual = format_text(ex["input"], [rule_name], ex.get("vars"), allow_scripts)
		except MissingDependency as e:
			results.append((i, None, ex["output"], str(e)))
			continue
		except RuleError as e:
			actual = f"<error: {e}>"
		results.append((i, actual == ex["output"], ex["output"], actual))
	return results

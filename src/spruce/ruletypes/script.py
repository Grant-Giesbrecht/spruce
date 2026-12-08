"""`script` rule type: run your own Python function for anything the other rule types can't express.

Settings:
	file = "my_rule.py"     a Python file, relative to the rule's own folder; or
	module = "pkg.mod"      an importable module
	function = "transform"  the function to call
	api = "text"            text: fn(text, vars) -> str, called once per run of text (markup added by
	                              earlier rules is left alone, and never passed in)
	                        doc:  fn(doc, vars), edits the spruce.Doc directly (full control: see
	                              Doc.splice, Doc.wrap_spans, Doc.map_text in spruce/core.py)
	returns = "text"        with api = "text": "text" (escaped if the output is HTML) or "html" (the
	                        returned string is inserted as-is, as markup)

Scripts run arbitrary code, so they are disabled unless you opt in: pass --allow-scripts, or set
the environment variable SPRUCE_ALLOW_SCRIPTS=1 (or allow_scripts=True in the Python API).
"""

import hashlib
import importlib
import importlib.util
import os
import sys
from pathlib import Path

from ..core import RuleError

_cache = {}


def scripts_allowed(ctx):
	return ctx.get("allow_scripts") or os.environ.get("SPRUCE_ALLOW_SCRIPTS", "") in ("1", "true", "yes")


def load_function(rule):
	name = rule.get("function", "transform")
	if "file" in rule:
		base = Path(rule["_path"]).parent if rule.get("_path") else Path.cwd()
		path = (base / rule["file"]).resolve()
		if not path.is_file():
			raise RuleError(f"script file not found: {path}")
		key = (str(path), path.stat().st_mtime)
		if key not in _cache:
			mod_name = "spruce_script_" + hashlib.sha1(str(path).encode()).hexdigest()[:12]
			spec = importlib.util.spec_from_file_location(mod_name, path)
			module = importlib.util.module_from_spec(spec)
			try:
				spec.loader.exec_module(module)
			except Exception as e:
				raise RuleError(f"error loading {path.name}: {type(e).__name__}: {e}")
			sys.modules[mod_name] = module
			_cache[key] = module
		module = _cache[key]
	elif "module" in rule:
		try:
			module = importlib.import_module(rule["module"])
		except ImportError as e:
			raise RuleError(f"cannot import {rule['module']}: {e}")
	else:
		raise RuleError("script rules need `file` or `module`")
	fn = getattr(module, name, None)
	if not callable(fn):
		raise RuleError(f"{getattr(module, '__name__', module)} has no function '{name}'")
	return fn


def rule_script(doc, rule, ctx):
	if not scripts_allowed(ctx):
		raise RuleError("script rules run Python code and are disabled; allow them with --allow-scripts "
			"or SPRUCE_ALLOW_SCRIPTS=1")
	fn = load_function(rule)
	vars_ = {**rule.get("vars", {}), **ctx.get("vars", {})}
	api = rule.get("api", "text")
	try:
		if api == "doc":
			fn(doc, vars_)
		elif api == "text":
			returns = rule.get("returns", "text")
			if returns not in ("text", "html"):
				raise RuleError("returns must be text or html")
			as_markup = returns == "html"

			def call(s):
				out = fn(s, vars_)
				if not isinstance(out, str):
					raise RuleError(f"{fn.__name__} returned {type(out).__name__}, expected str")
				return [(as_markup, out)]
			doc.expand_text(call)
			if as_markup:
				doc.html = True
		else:
			raise RuleError("api must be text or doc")
	except RuleError:
		raise
	except Exception as e:
		raise RuleError(f"{fn.__name__} raised {type(e).__name__}: {e}")

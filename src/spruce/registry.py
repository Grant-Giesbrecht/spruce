"""Finding and loading rule files.

Rules are TOML files named <rule-name>.toml. They are looked up in these sources, first match wins:

	1. env      Directories in the SPRUCE_RULES environment variable (os.pathsep separated)
	2. project  .spruce/rules in the current directory or any parent
	3. user     Your personal rules folder (see user_rules_dir())
	4. <pack>   Rule packs installed from PyPI, registered under the "spruce.rules" entry point
	5. builtin  Rules shipped with spruce

A rule can also be given as a direct path to a .toml file.
"""

import os
import sys
import tomllib
from importlib import resources
from importlib.metadata import entry_points
from pathlib import Path

from .core import RuleError, decode_text, validate_rule

ENTRY_POINT_GROUP = "spruce.rules"


def user_rules_dir():
	"""Platform-appropriate personal rules folder."""
	if sys.platform == "win32":
		base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
	else:
		base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
	return Path(base) / "spruce" / "rules"


def project_rules_dir(start=None):
	"""Nearest .spruce/rules folder at or above the current directory, or None."""
	here = Path(start or os.getcwd()).resolve()
	for d in (here, *here.parents):
		cand = d / ".spruce" / "rules"
		if cand.is_dir():
			return cand
	return None


def builtin_rules_dir():
	return resources.files("spruce") / "rules"


def _pack_dirs():
	"""(pack name, directory) for each installed rule pack.

	A pack registers in its pyproject.toml:
		[project.entry-points."spruce.rules"]
		mypack = "mypack_package"           # a package whose folder holds the .toml files
	The entry point may also name a str/Path attribute or a function returning a directory.
	"""
	out = []
	for ep in entry_points(group=ENTRY_POINT_GROUP):
		try:
			obj = ep.load()
			if callable(obj):
				obj = obj()
			if hasattr(obj, "__path__") or hasattr(obj, "__file__"):
				obj = resources.files(obj)
			out.append((ep.name, obj))
		except Exception as e:  # a broken pack shouldn't break spruce
			print(f"spruce: skipping rule pack '{ep.name}': {e}", file=sys.stderr)
	return out


def rule_sources():
	"""Ordered list of (source label, directory). Directories may not exist."""
	sources = []
	env = os.environ.get("SPRUCE_RULES")
	if env:
		sources.extend(("env", Path(d)) for d in env.split(os.pathsep) if d)
	proj = project_rules_dir()
	if proj:
		sources.append(("project", proj))
	sources.append(("user", user_rules_dir()))
	sources.extend(_pack_dirs())
	sources.append(("builtin", builtin_rules_dir()))
	return sources


def load_rule_file(path, name=None):
	path = Path(path) if not hasattr(path, "read_bytes") else path
	try:
		rule = tomllib.loads(decode_text(path.read_bytes()))
	except tomllib.TOMLDecodeError as e:
		raise RuleError(f"invalid TOML in {path}: {e}")
	validate_rule(rule, str(path))
	rule["_name"] = name or Path(str(path)).stem
	rule["_path"] = str(path)
	return rule


def find_rule(name):
	"""Return the path of a rule, given its name or a path to a .toml file."""
	if name.endswith(".toml") or "/" in name or "\\" in name:
		if os.path.isfile(name):
			return Path(name).resolve()
		raise RuleError(f"rule file not found: {name}")
	for _label, d in rule_sources():
		cand = d / f"{name}.toml"
		if cand.is_file():
			return cand
	raise RuleError(f"no rule named '{name}' (see spruce --list)")


def resolve(name):
	"""Resolver for core.apply_rule: name -> (unique key, rule dict)."""
	path = find_rule(name)
	return str(path), load_rule_file(path, Path(str(path)).stem if not name.endswith(".toml") else None)


def all_rules():
	"""Every rule from every source: list of dicts with name, source, dir, path, shadowed, rule or error."""
	seen = set()
	rows = []
	for label, d in rule_sources():
		if not d.is_dir():
			continue
		for f in sorted(d.iterdir(), key=lambda p: p.name):
			if not f.name.endswith(".toml"):
				continue
			name = f.name[:-5]
			row = {"name": name, "source": label, "dir": d, "path": f, "shadowed": name in seen}
			seen.add(name)
			try:
				row["rule"] = load_rule_file(f, name)
			except RuleError as e:
				row["error"] = str(e)
			rows.append(row)
	return rows

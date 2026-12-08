"""Command-line interface for spruce."""

import argparse
import shutil
import sys
from pathlib import Path

from . import __version__, check_examples, clipboard, format_text, registry
from .core import RULE_TYPES, RuleError
from importlib import resources

EPILOG = """\
examples:
  spruce console_html -c                     clipboard -> collapsible HTML -> clipboard
  spruce console_html log_levels -i run.log  apply two rules to a file, print the result
  spruce console_html -s title="Sweep 4" -c  fill a template variable
  spruce --new my_rule --type regex          start a new personal rule from a template
  spruce --list                              show available rules

Input defaults to stdin when piped, otherwise the clipboard.
"""


def build_parser():
	p = argparse.ArgumentParser(
		prog="spruce",
		description="Spruce up plain text by applying formatting rules in sequence.",
		epilog=EPILOG,
		formatter_class=argparse.RawDescriptionHelpFormatter,
	)
	p.add_argument("rules", nargs="*", help="Rule names (or paths to .toml rule files), applied in order.")

	io = p.add_argument_group("input/output")
	io.add_argument("-i", "--input", help="Input file ('-' for stdin).")
	io.add_argument("-p", "--paste", action="store_true", help="Read input from the clipboard.")
	io.add_argument("-o", "--output", help="Write the result to this file.")
	io.add_argument("-c", "--copy", action="store_true", help="Copy the result to the clipboard (instead of printing it).")
	io.add_argument("-s", "--set", action="append", default=[], metavar="KEY=VALUE", help="Set a template variable used by rules. Repeatable.")
	io.add_argument("--preview", action="store_true", help="Open the result in a web browser.")
	io.add_argument("--allow-scripts", action="store_true", help="Let `script` rules run their Python code (or set SPRUCE_ALLOW_SCRIPTS=1).")

	mg = p.add_argument_group("managing rules")
	mg.add_argument("-l", "--list", action="store_true", help="List available rules.")
	mg.add_argument("--show", metavar="RULE", help="Print a rule file.")
	mg.add_argument("--where", action="store_true", help="Show where rules are looked up, in priority order.")
	mg.add_argument("--new", metavar="NAME", help="Create a new rule from a template (see --type) in your rules folder.")
	mg.add_argument("--type", default="regex", choices=sorted(RULE_TYPES), help="Rule type for --new. Default: regex.")
	mg.add_argument("--add", nargs="+", metavar="FILE", help="Copy rule file(s) into your rules folder.")
	mg.add_argument("--project", action="store_true", help="With --new/--add: use ./.spruce/rules instead of your personal folder.")
	mg.add_argument("--force", action="store_true", help="With --new/--add: overwrite existing files.")
	mg.add_argument("--test", nargs="*", metavar="RULE", help="Check rules against their [[examples]] (all rules if none named).")
	p.add_argument("-V", "--version", action="version", version=f"spruce {__version__}")
	return p


##############################################################################
# Rule management commands
##############################################################################

def cmd_list():
	rows = registry.all_rules()
	if not rows:
		print("No rules found. Run spruce --where to see where rules are looked up.")
		return 0
	w = max(len(r["name"]) for r in rows)
	tw = max(len(r["rule"]["type"]) if "rule" in r else 5 for r in rows) + 2
	cur = None
	for r in rows:
		if (r["source"], r["dir"]) != cur:
			cur = (r["source"], r["dir"])
			print(f"\n{r['source']}: {r['dir']}")
		if "rule" in r:
			typ, desc = r["rule"]["type"], r["rule"].get("description", "")
		else:
			typ, desc = "ERROR", r["error"]
		note = "  (shadowed)" if r["shadowed"] else ""
		print(f"  {r['name']:<{w}}  {'[' + typ + ']':<{tw}}  {desc}{note}")
	return 0


def cmd_where():
	for i, (label, d) in enumerate(registry.rule_sources(), 1):
		exists = "" if d.is_dir() else "  (does not exist yet)"
		print(f"{i}. {label:<8} {d}{exists}")
	if registry.project_rules_dir() is None:
		print("   (no project folder: create .spruce/rules in a project to share rules with it)")
	return 0


def target_dir(project):
	d = Path.cwd() / ".spruce" / "rules" if project else registry.user_rules_dir()
	d.mkdir(parents=True, exist_ok=True)
	return d


def cmd_new(name, rtype, project, force):
	dest = target_dir(project) / f"{name}.toml"
	if dest.exists() and not force:
		print(f"spruce: {dest} already exists (use --force to overwrite)", file=sys.stderr)
		return 1
	templates = resources.files("spruce") / "templates"
	template = (templates / f"{rtype}.toml").read_text(encoding="utf-8")
	dest.write_text(template.replace("{{name}}", name), encoding="utf-8")
	print(f"Created {dest}")
	if rtype == "script":
		py_dest = dest.with_suffix(".py")
		if py_dest.exists() and not force:
			print(f"Kept existing {py_dest}")
		else:
			py_dest.write_text((templates / "script.py").read_text(encoding="utf-8"), encoding="utf-8")
			print(f"Created {py_dest}")
	extra = " --allow-scripts" if rtype == "script" else ""
	print(f"Edit it, then try: spruce {name} -i some_file.txt{extra}   (or spruce --test {name}{extra})")
	return 0


def cmd_add(files, project, force):
	d = target_dir(project)
	rc = 0
	for f in files:
		src = Path(f)
		try:
			registry.load_rule_file(src)  # validate before installing
		except (RuleError, OSError) as e:
			print(f"spruce: not adding {f}: {e}", file=sys.stderr)
			rc = 1
			continue
		dest = d / (src.stem + ".toml")
		if dest.exists() and not force:
			print(f"spruce: {dest} already exists (use --force to overwrite)", file=sys.stderr)
			rc = 1
			continue
		shutil.copyfile(src, dest)
		print(f"Added {src.stem} -> {dest}")
	return rc


def cmd_test(names, allow_scripts=False):
	if not names:
		names = [r["name"] for r in registry.all_rules() if not r["shadowed"] and "rule" in r and r["rule"].get("examples")]
	failed = total = skipped = 0
	for name in names:
		results = check_examples(name, allow_scripts)
		if not results:
			print(f"  -    {name}: no [[examples]]")
			continue
		for i, ok, expected, actual in results:
			if ok is None:
				skipped += 1
				print(f"  skip {name} #{i}: {actual}")
				continue
			total += 1
			if ok:
				print(f"  ok   {name} #{i}")
			else:
				failed += 1
				print(f"  FAIL {name} #{i}\n    expected: {expected!r}\n    actual:   {actual!r}")
	skip_note = f" ({skipped} skipped: missing optional dependencies)" if skipped else ""
	print(f"\n{total - failed}/{total} examples passed{skip_note}")
	return 1 if failed else 0


##############################################################################
# Main
##############################################################################

def read_input(args):
	if args.input and args.input != "-":
		with open(args.input, encoding="utf-8", errors="replace") as fh:
			return fh.read()
	if args.input == "-" or (not args.paste and not sys.stdin.isatty()):
		sys.stdin.reconfigure(encoding="utf-8", errors="replace")
		return sys.stdin.read()
	text = clipboard.read()
	if not text.strip():
		raise RuntimeError("clipboard is empty")
	return text


def run(args, parser):
	if args.list:
		return cmd_list()
	if args.where:
		return cmd_where()
	if args.show:
		path = registry.find_rule(args.show)
		print(f"# {path}")
		print(Path(str(path)).read_text(encoding="utf-8"))
		return 0
	if args.new:
		return cmd_new(args.new, args.type, args.project, args.force)
	if args.add:
		return cmd_add(args.add, args.project, args.force)
	if args.test is not None:
		return cmd_test(args.test, args.allow_scripts)
	if not args.rules:
		parser.error("give at least one rule (see spruce --list)")

	vars_ = {}
	for kv in args.set:
		if "=" not in kv:
			parser.error(f"--set expects KEY=VALUE, got '{kv}'")
		k, v = kv.split("=", 1)
		vars_[k.strip()] = v

	result = format_text(read_input(args), args.rules, vars_, args.allow_scripts)

	if args.output:
		with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
			fh.write(result if result.endswith("\n") else result + "\n")
	if args.copy:
		clipboard.write(result)
		print(f"spruce: copied {len(result)} characters to clipboard", file=sys.stderr)
	if args.preview:
		import tempfile
		import webbrowser
		with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as fh:
			fh.write("<!DOCTYPE html><meta charset='utf-8'>"
				"<body style='background:#1e1e1e;color:#ddd;font-family:sans-serif'>\n" + result + "\n</body>")
		webbrowser.open(Path(fh.name).as_uri())
	if not (args.output or args.copy):
		print(result, end="" if result.endswith("\n") else "\n")
	return 0


def main(argv=None):
	for stream in (sys.stdout, sys.stderr):
		try:
			stream.reconfigure(encoding="utf-8")
		except AttributeError:
			pass
	parser = build_parser()
	args = parser.parse_args(argv)
	try:
		return run(args, parser)
	except RuleError as e:
		print(f"spruce: {e}", file=sys.stderr)
		return 2
	except (OSError, RuntimeError) as e:
		print(f"spruce: {e}", file=sys.stderr)
		return 1

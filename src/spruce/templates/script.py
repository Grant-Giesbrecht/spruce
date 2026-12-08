"""Python code for a spruce `script` rule.

With api = "text", spruce calls transform(text, vars) and uses the string it returns. If earlier
rules added markup, it is called once for each run of text between tags (the tags are never passed in).
`vars` holds the rule's [vars] merged with any -s values (as strings when they come from -s).
"""

import re

UNITS = ["bytes", "KB", "MB", "GB", "TB"]


def human(n, precision):
	size = float(n)
	unit = 0
	while size >= 1024 and unit < len(UNITS) - 1:
		size /= 1024
		unit += 1
	return f"{size:.{precision}f} {UNITS[unit]}" if unit else f"{int(size)} bytes"


def transform(text, vars):
	"""Example: rewrite byte counts like '1536 bytes' as '1.5 KB'."""
	precision = int(vars.get("precision", 1))
	return re.sub(r"\b(\d+) bytes\b", lambda m: human(m.group(1), precision), text)

# Contributing to spruce

## Contributing a rule

Rules that are useful beyond one person's setup are welcome as built-in rules: common log formats,
Markdown/HTML conversions, case styles, popular tools' console colors, and so on.

1. Write and try it locally:
   ```
   spruce --new my_rule --type regex     # creates a commented template in your rules folder
   spruce my_rule -i sample.txt
   ```
2. Add at least one `[[examples]]` block with a realistic input and the exact expected output, then
   check it with `spruce --test my_rule`.
3. Copy the file to `src/spruce/rules/my_rule.toml` and open a pull request.

Guidelines:
- **Name**: `snake_case`, describing the effect (`log_levels`, `pytest_html`), not the person.
- **`description`**: one line, shown by `spruce --list`.
- **Comments**: explain non-obvious regexes and settings. Rule files are read by users as examples.
- **Colors**: prefer ones that read on both light and dark backgrounds.

The test suite runs every built-in rule's `[[examples]]` automatically, so no Python is needed.

Rules that only make sense for one tool or lab are better shipped as a
[rule pack](README.md#sharing-rules) or kept in a project's `.spruce/rules/`.

## Contributing code

```
pip install -e ".[dev]"
pytest
```

- Rule types live in `src/spruce/core.py`. A rule type is a function `(doc, rule, ctx) -> None`,
  registered in `RULE_TYPES`. Use `doc.map_text` to change text, and `doc.wrap_spans` or
  `doc.add_prefix`/`add_suffix` to add markup. Set `doc.html = True` if the rule emits HTML.
- A new rule type also needs a template in `src/spruce/templates/<type>.toml` (with a passing
  example; the tests check it) and a row in the README's rule-types table.
- Rule lookup is in `registry.py`, the command line in `cli.py`, clipboard support in `clipboard.py`.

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
pip install -e ".[dev]"     # includes Pygments, so the highlight tests run too
pytest
```

- A rule type is a function `(doc, rule, ctx) -> None`, registered in `RULE_TYPES` in
  `src/spruce/core.py`. The simple ones live in `core.py`; larger ones get a module in
  `src/spruce/ruletypes/`. Tools for editing the document (see `Doc` in `core.py`):
  - `doc.plain()`: the text without markup. Positions in it are what the other methods take.
  - `doc.map_text(fn)`: change text in place, eg. case changes.
  - `doc.wrap_spans(spans)`: put tags around ranges.
  - `doc.splice(edits)`: replace, insert or delete ranges.
  - `doc.expand_text(fn)`: turn each run of text into new text and markup.
  - `doc.add_prefix` / `doc.add_suffix`: add markup around everything.
  - Set `doc.html = True` if the rule emits HTML.
- Raise `RuleError` for bad settings, and `MissingDependency` when an optional package is missing
  (examples are then reported as skipped rather than failed).
- A new rule type also needs a template in `src/spruce/templates/<type>.toml` (with a passing
  example; the tests check it) and a row in the README's rule-types table.
- Rule lookup is in `registry.py`, the command line in `cli.py`, clipboard support in `clipboard.py`.

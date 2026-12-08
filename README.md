# spruce

**Spruce up plain text.** `spruce` applies a sequence of formatting *rules* to text from a file, a pipe,
or your clipboard. Rules are small TOML files that are easy to write, share and test.

The motivating use case: turning console output into colored, collapsible HTML that renders nicely in
[Obsidian](https://obsidian.md) notes, while keeping the original indentation.

```
saved run3.png                                  <details>
  path:  \\server\data\run3.png        ──►      <summary>Console Log Output (Click to expand)</summary>
  tags:  TDR, TWPA                              <pre style="white-space: pre-wrap;">
                                                <span style="color: #4caf50;">saved</span> <span style="color: #00bcd4;">run3.png</span>
                                                  path:  \\server\data\run3.png
                                                  tags:  TDR, TWPA</pre>
                                                </details>
```

## Install

```
pip install spruce             # from PyPI
pip install -e ".[dev]"        # from a clone, for development
```

Requires Python 3.11+. No required dependencies. Clipboard support is built in for Windows, macOS
(`pbcopy`) and Linux (`wl-clipboard`, `xclip` or `xsel`); `pip install "spruce[clipboard]"` adds
`pyperclip` as a fallback.

## Quick start

```
spruce console_html -c                      # clipboard -> collapsible HTML -> clipboard
spruce console_html log_levels -i run.log   # apply two rules in order, print the result
spruce console_html -s title="Sweep 4" -c   # fill in a template variable
some_command | spruce log_levels            # pipe text in
spruce --list                               # see every available rule
```

### Command reference

| Option | Meaning |
|---|---|
| `RULE [RULE ...]` | Rule names (or paths to `.toml` files), applied left to right |
| `-i FILE` | Read input from a file (`-` for stdin) |
| `-p` | Read input from the clipboard |
| *(neither)* | Read piped stdin if there is any, otherwise the clipboard |
| `-o FILE` | Write the result to a file |
| `-c` | Copy the result to the clipboard instead of printing it |
| `-s KEY=VALUE` | Set a template variable (repeatable), eg. the `{title}` in `console_html` |
| `--preview` | Open the result in a web browser |
| `-l`, `--list` | List available rules, grouped by where they come from |
| `--show RULE` | Print a rule's file |
| `--where` | Show the folders rules are loaded from, in priority order |
| `--new NAME --type TYPE` | Create a new rule from a commented template |
| `--add FILE ...` | Copy rule files into your personal rules folder |
| `--project` | With `--new`/`--add`: use `./.spruce/rules` instead of your personal folder |
| `--test [RULE ...]` | Check rules against their built-in examples |

## Built-in rules

| Rule | What it does |
|---|---|
| `console_html` | Wrap text in `<details><pre>`: collapsible, line-wrapping, indentation-preserving |
| `log_levels` | Color `ERROR`, `WARN`, `SUCCESS`, `INFO`, `DEBUG`, ... |
| `code_fence` | Wrap text in a Markdown code block (`-s lang=python`) |
| `strip_trailing_space` | Remove trailing whitespace from every line |
| `upper`, `lower`, `title_case` | Change case |
| `camel_case`, `pascal_case`, `snake_case` | `helloBigWorld`, `HelloBigWorld`, `hello_big_world` (per line) |

## Writing rules

Start from a template:

```
spruce --new my_rule --type regex
```

This creates `my_rule.toml` in your personal rules folder, with comments explaining every option.
Edit it, then run `spruce my_rule -i some_file.txt`. Here is a complete rule that colors the word
`saved` green and the filename after it cyan:

```toml
description = "Mimic my tool's console colors"
type = "regex"

[[patterns]]
regex = '^(saved) (\S.*?)[ \t]*$'
styles = ["#4caf50", "#00bcd4"]       # one style per capture group

[[examples]]                           # optional, but doubles as a test: spruce --test my_rule
input = "saved a.png"
output = '<span style="color: #4caf50;">saved</span> <span style="color: #00bcd4;">a.png</span>'
```

### Rule types

| `type` | Purpose | Key settings |
|---|---|---|
| `case` | Change letter case | `mode` = `upper` `lower` `title` `camel` `pascal` `snake` `kebab` |
| `replace` | Regex substitutions on the text | `[[subs]]` with `pattern`, `replace`, `ignore_case` |
| `keywords` | Wrap words in styled tags | `[keywords]` table: `WORD = style`; `whole_word`, `case_sensitive` |
| `regex` | Wrap matches or capture groups in styled tags | `[[patterns]]` with `regex`, `style` (whole match) and/or `styles` (per group) |
| `wrap` | Add a prefix/suffix around everything | `prefix`, `suffix`, `[vars]` for `{placeholders}`, `html`, `strip`, `protect_blank_lines` |
| `chain` | Run other rules in order | `rules = ["a", "b"]` |

A **style** can be a color (`"#4caf50"`, `"teal"`), raw CSS (`"font-weight: bold;"`), or a table:
`{ color, background, bold, italic, underline, style, class, tag }`.

Every rule may have a `description` (shown in `--list`) and `[[examples]]` (checked by `--test`).

### How rules combine

- Rules run in the order given. Use a `chain` rule to save a recipe under one name.
- Tags and wrappers added by a rule are **invisible to later rules**: a keyword rule never matches
  inside a `<summary>` added earlier, and `^`/`$` in a regex always refer to the original lines.
  New tags nest inside existing ones.
- If any rule produces HTML, the original text is HTML-escaped on output (`<` becomes `&lt;`, etc).
  Rules that only change text (`case`, `replace`) and wrappers with `html = false` leave it alone.

## Where rules live

Rules are looked up by file name (`my_rule` -> `my_rule.toml`). The first match wins:

1. **env**: folders in the `SPRUCE_RULES` environment variable (separated by `;` on Windows, `:` elsewhere)
2. **project**: `.spruce/rules/` in the current folder or any parent, so a repo can carry its own rules
3. **user**: your personal folder: `%APPDATA%\spruce\rules` on Windows, `~/.config/spruce/rules` elsewhere
4. **rule packs**: installed Python packages that provide rules (see below)
5. **builtin**: rules shipped with spruce

`spruce --where` prints the exact folders. `spruce --list` marks rules hidden by a higher-priority one
as *(shadowed)*, so you can override a built-in rule by creating one with the same name.

## Sharing rules

- **A single rule**: send the `.toml` file. The recipient runs `spruce --add my_rule.toml`.
- **With a project**: commit them to `.spruce/rules/` in the repo. Anyone working in that repo gets them.
- **As a rule pack on PyPI**: put the `.toml` files in a package and register it with an entry point
  in the pack's `pyproject.toml`. Its rules show up in spruce once the package is installed.

  ```toml
  [project.entry-points."spruce.rules"]
  lab_rules = "spruce_lab_rules"     # a package whose folder contains the .toml files
  ```
- **Into spruce itself**: see [CONTRIBUTING.md](CONTRIBUTING.md). Generally useful rules are welcome.

## Python API

```python
import spruce

spruce.format_text("hello big world", ["pascal_case"])            # 'HelloBigWorld'
spruce.format_text(log, ["console_html"], vars={"title": "Run 4"})
spruce.format_text("x ERROR", [{"type": "keywords", "keywords": {"ERROR": "red"}}])  # inline rule
```

## Notes

- **Obsidian**: Markdown ends an HTML block at the first blank line, which breaks a pasted log.
  `console_html` fills blank lines with a non-breaking space to prevent this (`protect_blank_lines`).
- **Windows PowerShell 5.1** sends piped text to programs as ASCII by default, which turns characters
  like `—` into `?`. Use the clipboard (`-c`/`-p`) or `-i FILE`, or add this to your PowerShell profile:
  `$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)`

## License

BSD 2-Clause. See [LICENSE](LICENSE).

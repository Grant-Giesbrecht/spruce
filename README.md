# spruce

**Spruce up plain text.** `spruce` applies a sequence of formatting *rules* to text from a file, a pipe,
or your clipboard. Rules are small TOML files that are easy to write, share and test.

The motivating use case: turning console output into colored, collapsible HTML that renders nicely in
[Obsidian](https://obsidian.md) notes, while keeping the original indentation.

```
saved run3.png                                  <details>
  path:  \\server\data\run3.png        ──►      <summary style="color: #9e9e9e;">Console Log Output (Click to expand)</summary>
  tags:  demo, run                              <pre style="white-space: pre-wrap;">
                                                <span style="color: #4caf50;">saved</span> <span style="color: #00bcd4;">run3.png</span>
                                                  path:  \\server\data\run3.png
                                                  tags:  demo, run</pre>
                                                </details>
```

## Install

```
pip install spruce-text        # from PyPI (installs the `spruce` command)
pip install -e ".[dev]"        # from a clone, for development
```

Requires Python 3.11+. No required dependencies. Optional extras:

- `pip install "spruce-text[highlight]"`: Pygments, for the syntax-highlighting rules
- `pip install "spruce-text[clipboard]"`: pyperclip, a fallback if the built-in clipboard support
  (Windows, macOS `pbcopy`, Linux `wl-clipboard`/`xclip`/`xsel`) doesn't work on your system
- `pip install "spruce-text[all]"`: both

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
| `-s KEY=VALUE` | Set a rule variable (repeatable), eg. the `{title}` in `console_html`. Overrides every default |
| `--preview` | Open the result in a web browser |
| `-l`, `--list` | List available rules, grouped by where they come from |
| `--show RULE` | Print a rule's file |
| `--where` | Show the folders rules are loaded from, in priority order |
| `--new NAME --type TYPE` | Create a new rule from a commented template |
| `--add FILE ...` | Copy rule files into your personal rules folder |
| `--project` | With `--new`/`--add`: use `./.spruce/rules` instead of your personal folder |
| `--test [RULE ...]` | Check rules against their built-in examples |
| `--allow-scripts` | Let `script` rules run their Python code |

## Built-in rules

| Rule | What it does |
|---|---|
| **Console output** | |
| `console_html` | Wrap text in `<details><pre>`: collapsible, line-wrapping, indentation-preserving |
| `console_ansi_html` | `ansi_html` + `console_html`: colored terminal output, keeping its original colors |
| `ansi_html` | Turn terminal color codes (ANSI escapes) into colored HTML |
| `strip_ansi` | Remove terminal color codes and other escape sequences |
| `log_levels` | Color `ERROR`, `WARN`, `SUCCESS`, `INFO`, `DEBUG`, ... |
| **Lines** | |
| `dedent` | Remove indentation shared by every line |
| `number_lines` | Number every line |
| `collapse_blank_lines` | Squash runs of blank lines into one |
| `strip_trailing_space` | Remove trailing whitespace from every line |
| **Tables and Markdown** | |
| `md_table` | CSV, TSV or column-aligned text (eg. command output) -> Markdown table |
| `html_table` | The same -> HTML table |
| `kv_bullets` | `key: value` lines -> Markdown bullets with bold keys |
| **Links** | |
| `autolink` | Make URLs of any scheme (`https://`, `nebula://`, ...) and `[[wikilinks]]` clickable |
| `autolink_paths` | Make Windows, network (`\\server\share`) and drive paths clickable `file:` links |
| `code_fence` | Wrap text in a Markdown code block (`-s lang=python`) |
| **Code** (needs `pip install "spruce-text[highlight]"`) | |
| `code_html` | Syntax-highlighted code in a dark `<pre>` block (`-s language=rust`; default python) |
| `highlight_code` | Just the syntax highlighting (monokai colors), no block |
| `code_pre` | Just the dark `<pre>` block |
| **Case** | |
| `upper`, `lower`, `title_case` | Change case |
| `camel_case`, `pascal_case`, `snake_case` | `helloBigWorld`, `HelloBigWorld`, `hello_big_world` (per line) |

### Colored console output

Many tools only print colors to a terminal. Capture them to a file (some tools need a flag such as
`--color=always`), then convert:

```
mytool --color=always > run.log
spruce console_ansi_html -i run.log -s title="Run 4" -c
```

Copying text out of a terminal window usually drops the colors, so this works from files and pipes
rather than the clipboard.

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
| `chain` | Run other rules in order | `rules = ["a", { rule = "b", vars = {...} }]`, `[vars]` |
| `template` | Rewrite each regex match with a template | `[[patterns]]` with `regex`, `template` (`{1}`, `{name}`, `{var}`, `{1:>8}`, `{1!url}`); `html` |
| `lines` | Filter and reshape lines | `keep`, `drop`, `blank_lines`, `head`, `tail`, `dedent`, `max_length`, `number`, `[[styles]]` |
| `table` | CSV / TSV / aligned columns / Markdown -> table | `format`, `output` (`markdown`/`html`), `header`, `columns`, `align`, `pretty` |
| `ansi` | Terminal color codes -> HTML | `strip_only`, `text_escapes`, `[palette]` |
| `highlight` | Syntax-highlight code (Pygments) | `language` (or `-s language=...`), `style`, `background` |
| `script` | Run your own Python function | `file` or `module`, `function`, `api` (`text`/`doc`), `returns`. Opt-in: see below |

A **style** can be a color (`"#4caf50"`, `"teal"`), raw CSS (`"font-weight: bold;"`), or a table:
`{ color, background, bold, italic, underline, style, class, tag }`.

Every rule may have a `description` (shown in `--list`) and `[[examples]]` (checked by `--test`).
`spruce --new NAME --type TYPE` creates a commented template for any type, with a working example.

### Links

Inside an HTML block (like `console_html`'s), Obsidian doesn't process Markdown, so `[text](url)`
and `[[Note]]` stay plain text. Add `autolink` to a chain to turn them into real links:

```toml
rules = ["console_html", "autolink", "log_levels"]
```

Your own `template` rules can build links too. A field's conversion says how its value goes in:

| Field | Inserted as |
|---|---|
| `{1}` | Text: HTML-escaped, and later rules can still style it |
| `{1!url}` | A link address: percent-encoded, and protected so later rules can't break the link |
| `{1!fileurl}` | A file path converted to a `file:` link (`C:\x` -> `file:///C:/x`) |
| `{1!attr}` | A protected attribute value (`title="..."`, `data-href="..."`) |

```toml
[[patterns]]
regex = 'ticket #(\d+)'
template = '<a href="https://tracker.example.com/{1!url}">{0}</a>'
```

Whether a link opens depends on the app showing it. Custom schemes like `nebula://` need a program
registered to handle them, and `file:` links (from `autolink_paths`) may be blocked or ask first.

### Script rules

When the declarative types can't express something, a `script` rule calls a Python function:

```toml
type = "script"
file = "sizes.py"        # next to the rule file
function = "transform"   # transform(text, vars) -> str
```

`spruce --new sizes --type script` creates both files, with a working example. Because scripts run
code, **they are disabled unless you opt in**: pass `--allow-scripts`, set `SPRUCE_ALLOW_SCRIPTS=1`,
or call `spruce.format_text(..., allow_scripts=True)`. Only enable them for rules you trust, and
especially be careful with rules that come with a project's `.spruce/rules` folder.

### Variables

Rules can take variables: `{name}` placeholders with defaults in the rule's `[vars]` table. Today
`wrap` rules use them in their `prefix` and `suffix`. `console_html` has two: `title` (the summary
line's text) and `summary_color` (light grey, `#9e9e9e`, by default).

```
spruce console_html -s title="Sweep 4" -s summary_color=teal -c
```

A `chain` can pass variables to the rules it runs, either to one step or to all of them:

```toml
type = "chain"
rules = [
	{ rule = "console_html", vars = { title = "Nebula saves" } },   # just this step
	"nebula_saved",
]

[vars]              # every step in this chain
title = "Nebula saves"
```

The caller always wins. From highest to lowest priority:

1. `-s` on the command line (or `vars=` in the Python API)
2. an outer chain that calls this chain
3. the step's `vars`
4. the chain's `[vars]`
5. the rule's own `[vars]` defaults

So a chain can set a sensible default title, and you can still override it for a single run.

### How rules combine

- Rules run in the order given. Use a `chain` rule to save a recipe under one name.
- Tags and wrappers added by a rule are **invisible to later rules**: a keyword rule never matches
  inside a `<summary>` added earlier, and `^`/`$` in a regex always refer to the original lines.
  New tags nest inside existing ones.
- Whitespace generated by `table` and `template` rules counts as text, so later rules still see
  separate words and lines.
- If any rule produces HTML, the original text is HTML-escaped on output (`<` becomes `&lt;`, etc).
  Rules that only change text (`case`, `replace`) and wrappers with `html = false` leave it alone.
- Order matters: `table` must come before rules that add markup, and `ansi`, `lines` and `template`
  work best early in a chain.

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

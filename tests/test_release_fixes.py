"""Regression tests for issues found in the pre-release review: encodings, escaping, unsafe link
schemes, input validation, error handling, and performance on large inputs."""

import time

import pytest

import spruce
from spruce import registry
from spruce.cli import main
from spruce.core import Doc, decode_text

ESC = chr(27)
BOM = chr(0xFEFF)
EM_DASH = chr(0x2014)


@pytest.fixture(autouse=True)
def isolated_rules(monkeypatch, tmp_path):
	monkeypatch.delenv("SPRUCE_RULES", raising=False)
	monkeypatch.setattr(registry, "user_rules_dir", lambda: tmp_path / "user_rules")
	monkeypatch.chdir(tmp_path)


##############################################################################
# Encodings: PowerShell 5.1 writes UTF-16 files; Notepad and others may add a UTF-8 BOM
##############################################################################

@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "utf-16-le-bom", "utf-16-be-bom"])
def test_decode_text(encoding):
	text = f"saved a.png {EM_DASH} ok\n"
	if encoding == "utf-16-le-bom":
		data = b"\xff\xfe" + text.encode("utf-16-le")
	elif encoding == "utf-16-be-bom":
		data = b"\xfe\xff" + text.encode("utf-16-be")
	else:
		data = text.encode(encoding)
	assert decode_text(data) == text


def test_invalid_utf8_is_replaced_not_fatal():
	assert decode_text(b"ok \xff\xfe!"[:3] + b"\x80") == "ok " + chr(0xFFFD)


def test_utf16_input_file(tmp_path, capsys):
	src = tmp_path / "ps51.log"
	src.write_bytes(b"\xff\xfe" + f"{ESC}[32msaved{ESC}[0m x".encode("utf-16-le"))
	assert main(["ansi_html", "-i", str(src)]) == 0
	assert capsys.readouterr().out == '<span style="color: #0dbc79;">saved</span> x\n'


def test_rule_files_with_bom_or_utf16(tmp_path, capsys):
	d = tmp_path / "user_rules"
	d.mkdir()
	(d / "bom.toml").write_bytes(("type = \"case\"\nmode = \"upper\"\n").encode("utf-8-sig"))
	(d / "wide.toml").write_bytes(b"\xff\xfe" + ("type = \"case\"\nmode = \"lower\"\n").encode("utf-16-le"))
	assert spruce.format_text("Ab", ["bom", "wide"]) == "ab"
	assert main(["--show", "wide"]) == 0
	assert 'mode = "lower"' in capsys.readouterr().out


##############################################################################
# Escaping and link safety
##############################################################################

def test_wrap_variables_cannot_break_out_of_attributes():
	out = spruce.format_text("x", ["console_html"], {"summary_color": 'red;" onclick="alert(1)', "title": "<b>"})
	assert 'onclick="' not in out
	assert '<summary style="color: red;&quot; onclick=&quot;alert(1);">&lt;b&gt;</summary>' in out


@pytest.mark.parametrize("url", ["javascript://x%0Aalert(1)", "JavaScript://x", "vbscript://x", "data://text/html,x"])
def test_autolink_skips_code_running_schemes(url):
	assert "<a " not in spruce.format_text(f"see {url}", ["autolink"])


def test_autolink_still_links_normal_schemes():
	out = spruce.format_text("xjavascript://a mydata://b", ["autolink"])
	assert out.count("<a ") == 2  # only the exact dangerous schemes are skipped


##############################################################################
# Validation and error messages instead of tracebacks
##############################################################################

@pytest.mark.parametrize("name", ["../escape", "a/b", "a\\b", "", ".hidden", "sp ace"])
def test_new_rejects_unsafe_names(name, tmp_path):
	assert main(["--new", name]) == 1
	assert not list(tmp_path.rglob("*.toml"))


def test_new_accepts_normal_names(tmp_path):
	assert main(["--new", "my-rule.v2"]) == 0
	assert (tmp_path / "user_rules" / "my-rule.v2.toml").is_file()


@pytest.mark.parametrize("rule", [
	{"type": "regex", "patterns": [{"regex": "(a)", "styles": {"nope": "red"}}]},  # IndexError
	{"type": "lines", "number": True, "number_start": "x"},                          # ValueError
	{"type": "replace", "subs": [{"replace": "x"}]},                                   # KeyError
])
def test_malformed_rules_give_rule_errors(rule):
	with pytest.raises(spruce.RuleError, match="malformed rule"):
		spruce.format_text("a", [rule])


def test_examples_missing_fields_reported(tmp_path, capsys):
	d = tmp_path / "user_rules"
	d.mkdir()
	(d / "half.toml").write_text('type = "case"\n[[examples]]\ninput = "a"\n')
	assert spruce.check_examples("half")[0][1] is False
	assert main(["--test", "half"]) == 1
	assert "missing input or output" in capsys.readouterr().out


def test_no_stdin(monkeypatch, capsys):
	# Some launchers start programs with no stdin at all; spruce should fall back to the clipboard
	from spruce import clipboard
	monkeypatch.setattr("sys.stdin", None)
	monkeypatch.setattr(clipboard, "read", lambda: "hello")
	assert main(["upper"]) == 0
	assert capsys.readouterr().out == "HELLO\n"


def test_bom_stripped_from_input():
	assert spruce.format_text(BOM + "x", ["upper"]) == "X"


##############################################################################
# Performance: big logs must stay roughly linear
##############################################################################

def test_large_input_is_fast():
	entry = ("saved run_{i}.graf\n  uri:  nebula://user@example.com/p~1/run_{i}.graf\n"
		"  status:  " + ESC + "[32mOK" + ESC + "[0m WARN ERROR\n")
	text = "".join(entry.format(i=i) for i in range(4000))  # about 0.4 MB, 12k lines
	start = time.perf_counter()
	out = spruce.format_text(text, ["console_ansi_html", "autolink", "log_levels",
		{"type": "lines", "number": True}])
	elapsed = time.perf_counter() - start
	assert out.count("<a href=") == 4000
	assert elapsed < 10, f"took {elapsed:.1f}s; something has gone quadratic"


def test_wrap_spans_many_segments():
	d = Doc("ab" * 20000)
	d.wrap_spans([(i, i + 1, "<i>", "</i>") for i in range(0, 40000, 2)])
	start = time.perf_counter()
	d.wrap_spans([(i, i + 1, "<b>", "</b>") for i in range(1, 40000, 2)])
	assert time.perf_counter() - start < 2
	assert d.render().startswith("<i>a</i><b>b</b><i>a</i>")

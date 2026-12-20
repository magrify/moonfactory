"""Local customer copy length checks. No network or generation.

Inline studio notes stay at 100 characters. Customer errors stay
at 90. Longer copy needs a named reason below, not a new exception
hidden in the scan.
"""

import ast
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / "platform" / "app.py").read_text()
failures = []

# Categories that may need more room. Values are exact markers in
# the current copy, so a new long note does not inherit a pass.
ALLOW = {
    "legal": ("Please accept the Terms of Service",
              "By continuing, you agree"),
    "security": ("A key has full account power",),
    "spend": ("Kling 4.0 at 4K. Sound costs",
              "Clip only content you own",
              "confirm_spend must be true"),
    "schema": ("reference_video_seconds", "dynamic_quote_sizes"),
    "prompts": ("placeholder=", "-frame-prompt",
                "Describe what happens"),
    "identifiers": ("<button", "<div", "<span", "<br>", "<svg",
                    "<path", "<rect", "viewBox="),
    "technical": ("Best with a video character sheet",),
}
ALLOWED = tuple(x for values in ALLOW.values() for x in values)

# The Surprise Me example prompts are prompt copy, in the
# prompts category above; they are allowed as exact strings
# from their own named array, so a new long note elsewhere
# does not inherit the pass.
_surp = APP[APP.index("const SURPRISE_SCENES = ["):]
_surp = _surp[:_surp.index("];") + 2]
SURPRISE = set(re.findall(r"'([^'\\]*(?:\\.[^'\\]*)*)'", _surp))


def check(ok, label):
    if not ok:
        failures.append(label)


def allowed(text):
    return text in SURPRISE or any(marker in text for marker in ALLOWED)


# Exact length copy. The line ships on the Help page. Its
# studio instance was the note under the old length picker;
# the exact composer (2026-12-19) carries lengths as a plain
# settings field with no note slot, so the studio instance
# is retired with the old form and the count is one.
length_line = "Longer videos join clips together. You pay per second."
check(APP.count(length_line) == 1, "length line is not in studio and Help")
check("'Longer videos need a payment.'" in APP, "free length note moved")
check("Longer videos are priced per segment" not in APP,
      "duplicate paid segment note returned")
check("Every model offers every length" not in APP,
      "false every length claim returned")
check("30, 45, 60, 90, and 120 seconds show where exact" in APP,
      "Help lost exact longer lengths")
check("does not clone a real person's" not in APP,
      "false voice cloning claim returned")
check("shelf is small" not in APP and "Dozens of image models" in APP,
      "image catalog size claim drifted")

# Static muted and helper notes in the studio and gallery.
surface = APP[APP.index("APP_HTML ="):]
for match in re.finditer(
        r'<p class="(?:muted|helper)[^"]*"[^>]*>(.*?)</p>',
        surface, re.S):
    text = html.unescape(re.sub(
        r"\s+", " ", re.sub(r"<[^>]+>", " ", match.group(1)))).strip()
    if text and not allowed(text):
        check(len(text) <= 100, f"inline note is {len(text)} chars. {text}")
        check(not re.search(r"[;—–]", text),
              f"inline note has banned punctuation. {text}")

# Motion picker notes carry no repeated free wait suffix.
block = APP[APP.index("const MOTION_NOTES = {"):]
block = block[:block.index("\n};")]
notes = re.findall(r"^  \w+: '([^']*)'", block, re.M)
check(len(notes) == 22, f"motion notes count drifted. {len(notes)}")
for note in notes:
    check(len(note) <= 100, f"motion note is {len(note)} chars. {note}")
    check("renders free" not in note, f"motion suffix returned. {note}")

# Dynamic studio strings. Prompt examples, legal acceptance, and
# markup identifiers are the named allows above.
for line in surface.splitlines():
    for value in re.findall(r"'([^'\\]*(?:\\.[^'\\]*)*)'", line):
        if len(value) > 100 and " " in value and not allowed(value):
            check(False, f"dynamic copy is {len(value)} chars. {value}")

# Controls help.
controls = ast.parse((ROOT / "platform" / "controls.py").read_text())
for node in ast.walk(controls):
    if isinstance(node, ast.Dict):
        for key, value in zip(node.keys, node.values):
            if isinstance(key, ast.Constant) and key.value == "help" \
                    and isinstance(value, ast.Constant):
                check(len(value.value) <= 90,
                      f"controls help is long. {value.value}")

# Served camera descriptions.
presets = json.loads((ROOT / "workflows" / "camera-presets" /
                      "presets-index.json").read_text())
for preset in presets.get("presets", []):
    text = preset.get("description") or ""
    check(len(text) <= 100, f"camera description is long. {text}")


def string_value(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant)
                       else "{}" for part in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = string_value(node.left), string_value(node.right)
        if left is not None or right is not None:
            return (left or "{}") + (right or "{}")
    return None


# Customer errors. Internal RuntimeError diagnostics and prompts
# are not customer copy and stay outside this scan.
for name in ("platform/app.py", "platform/clipping.py",
             "platform/shorts.py", "platform/controls.py",
             "platform/mcp_server.py", "cli/moonfactory.py"):
    tree = ast.parse((ROOT / name).read_text())
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func.id if isinstance(node.func, ast.Name) else ""
        values = []
        if func == "HTTPException":
            values = [string_value(k.value) for k in node.keywords
                      if k.arg == "detail"]
        elif func in ("ValueError", "ToolError", "CliError"):
            values = [string_value(arg) for arg in node.args[:1]]
        for value in values:
            if value and not allowed(value):
                check(len(value) <= 90,
                      f"{name} error is {len(value)} chars. {value}")

# The API docs MCP paragraph stays one short paragraph.
mcp = APP[APP.index("<h2>Agents and the command line</h2>"):]
mcp = mcp[:mcp.index("<pre>")]
mcp_text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", mcp)).strip()
check(len(mcp_text) <= 380, f"API MCP paragraph grew. {len(mcp_text)}")

# README paragraphs stay scannable.
readme = (ROOT / "README.md").read_text()
for paragraph in re.split(r"\n\s*\n", readme):
    text = re.sub(r"\s+", " ", paragraph).strip()
    if text and not text.startswith(("#", "[")):
        check(len(text) <= 190, f"README paragraph is long. {text}")

if failures:
    print("FAIL")
    for failure in failures:
        print("-", failure)
    sys.exit(1)
print("PASS check_customer_copy")

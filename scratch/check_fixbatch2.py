"""Fix batch 2 (Jack's live phone testing, 2026-12-19):
sheet cutoffs, enhance failure surface, audio length,
mode-aware Surprise me, Character chip ahead of Refs.

Static pins for the shipped shapes; the behavior itself
is proven in the fixture probes (editor geometry at
390x844, enhance success/failure with mocked transport,
Suno duration reaching the quote payload, per-family
surprise pools) and re-proven live after deploy.
"""
import pathlib

SRC = pathlib.Path(__file__).resolve().parent.parent.joinpath(
    "platform", "app.py").read_text(encoding="utf-8")

fails = []


def check(cond, label):
    if cond:
        print("ok -", label)
    else:
        print("FAIL -", label)
        fails.append(label)


# Item 1: the settings editor sizes to its content and
# scrolls its values instead of spilling its foot row.
check("grid-template-rows: 38px 40px minmax(0, 1fr) auto 36px; height: auto; "
      "min-height: 284px; max-height: min(82svh, 600px)" in SRC,
      "mobile editor height is content-sized and viewport-capped")
check("min-height: 0; overflow-y: auto; overscroll-behavior: contain;" in SRC,
      "editor values scroll internally")
check(".mfx-hero #tooltabs {\n  mask-image:" in SRC,
      "settings tab row fades at the scroll edge like the strip")
check("overflow-y: auto; overscroll-behavior: contain; scrollbar-width: thin;" in SRC,
      "sheet dialog declares its own vertical scroll")

# Item 2: a failed enhance names itself in a note under
# the box; the box only ever holds a real suggestion or
# the user's own words; Use suggestion starts disabled.
check("err.detail = body && typeof body.detail === 'string'" in SRC,
      "api() carries the server's plain detail on the error")
check('id="suggest-note"' in SRC, "enhance sheet has a failure note line")
check("btn('apply', 'Use suggestion', 'primary', 'disabled')" in SRC,
      "Use suggestion starts disabled")
check("fail((e && e.detail)" in SRC,
      "enhance failure writes the server detail to the note")
check("if (ap) ap.disabled = false;" in SRC,
      "a landed suggestion enables Use suggestion")

# Item 3: Suno's length rides in the first settings tab,
# inside the first editor page; field help renders.
check("Song: ['suno_model', 'title', 'custom_mode', 'duration', 'instrumental']" in SRC,
      "Suno duration sits in the Song group on the first editor page")
check("if (cf.help) f.help = cf.help;" in SRC,
      "controlToField carries registry help text")
check("`<p class=" in SRC and "esc(f.help)" in SRC and ".fhint {" in SRC,
      "renderField renders field help")

# Item 4: Surprise me draws from the shared per-kind pools.
check("import('/cinematic/Surprise.mjs')" in SRC,
      "composer lazy-loads the shared surprise pools")
check("surpriseNextFn = m.createSurprise();" in SRC,
      "composer builds the shared surprise picker")
check("'Sound effects': 'sound'" in SRC and "Voice: 'speech'" in SRC,
      "audio tasks map to their own pools by family")

# Added item: the Character chip rides ahead of Refs.
check("segs.splice(at, 0, { role: 'Characters', html: charChip })" in SRC,
      "strip splices the Characters chip before the Reference segment")

print("FAILURES:", len(fails))
raise SystemExit(1 if fails else 0)

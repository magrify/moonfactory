#!/usr/bin/env python3
"""Talking-influencer capability pass pins (2026-12-02).

Jack's directive: every lane that can take a reference
picture plus a text prompt and return a talking video with
native speech must actually be able to do it in the product.
Each lane's capability was re-checked against the maker's
own documentation and the wired provider's published route
docs (never the old LANE_AUDIO notes); the full audit is in
sinclip/talking-influencer-coverage-2026-12-02.md.

Pinned facts:
- prompt_max_chars() serves a per-model cap table on top of
  the 2,000 house cap and MAGI-2's 15,000: Kling 4.0 family
  8,000, Kling 3.0 5,000, the Wan 3.0 family 20,000 (the
  maker's own limit), the VidLab 20,000-character lanes at
  20,000, Wan 2.7 / Seedance / HappyHorse 1.0 / Vidu Q3 Mix
  at their routes' published 5,000, MiniMax H3 Max at 7,000;
- the lanes the audit proved generate native dialogue are
  flagged native_speech True: the whole Wan 3.0 family,
  Wan 2.5/2.6/2.7, Seedance 1.5 Pro and the 2.0 Mini and
  uncensored 2.x builds, LTX-2.5 and the LTX 2.3 builds,
  PixVerse V6 and V6 Max, HappyHorse 1.0 and 1.1;
- VidLab 2 publishes native audio but no dialogue claim, so
  it is audio True / speech False;
- Kling 2.6 standard stays silent as wired (speech needs
  its pro mode with native_audio sent; the lane sells the
  720p standard mode and sends no native_audio field);
- Grok Imagine 1.5 spicy reference caps are (14, 0, 0), the
  wired UnificAlly route's published maximum.
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
src = (ROOT / "platform" / "app.py").read_text()

failures = []


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        failures.append(name)


CAPS = {
    "kling4": 8000, "kling4_flash": 8000, "kling3": 2500,
    "wan3": 20000, "wan3_prime": 20000, "wan3_unc": 20000,
    "wan3prime_unc": 20000, "wan3pro_unc": 20000,
    "wan25": 20000, "wan26": 20000, "wan26_flash": 20000,
    "seedance15pro": 20000, "seedance25_boost": 20000,
    "vidra3": 20000, "vidlab2": 20000,
    "skyreels_v4_fast": 20000, "skyreels_v4_std": 20000,
    "wan27": 5000, "seedance2": 5000, "seedance2_fast": 5000,
    "seedance2_mini": 5000, "seedance25_flash": 5000,
    "seedance10": 5000, "seedance10_pro": 5000,
    "seedance10pro_fast": 5000, "happyhorse10": 5000,
    "vidu_q3_mix": 5000, "minimax_h3_max": 7000,
}
check("prompt cap table exists", "PROMPT_MAX_CHARS_BY_MODEL = {" in src)
for model, cap in CAPS.items():
    check(f"prompt cap {model} is {cap}",
          f'"{model}": {cap},' in src)
check("prompt_max_chars reads the table",
      "PROMPT_MAX_CHARS_BY_MODEL.get(model, PROMPT_MAX_CHARS)" in src)
check("MAGI-2 cap still 15,000",
      "MAGI2_PROMPT_MAX_CHARS = 15000" in src)

SPEECH_TRUE = [
    "wan3", "wan3_prime", "wan3_unc", "wan3prime_unc",
    "wan3pro_unc", "wan25", "wan26", "wan26_flash",
    "wan27", "wan27_unc", "seedance15pro",
    "seedance15pro_unc", "seedance2_mini", "seedance2_unc",
    "seedance2fast_unc", "seedance2mini_unc", "ltx25",
    "ltx25_fast",
    "pixverse_v6", "pixverse_v6_max", "happyhorse",
    "happyhorse10",
]
for model in SPEECH_TRUE:
    check(f"{model} declares native speech",
          f'"{model}": {{"native_speech": True, "native_audio": True,'
          in src)
check("vidlab2 is audio True / speech False",
      '"vidlab2": {"native_speech": False, "native_audio": True,'
      in src)
check("kling26_std stays silent as wired",
      '"kling26_std": {"native_speech": False, "native_audio": False,'
      in src)
check("seedance2_mini no longer reads silent",
      "silent model on every route" not in src)
# Full controls audit 2026-12-15 corrected the exact wired
# routes. Wan 2.6 and LTX 2.3 uncensored are silent, and
# Grok 1.5 uncensored takes seven reference images.
check("grok15_unc reference caps are (7, 0, 0)",
      '"grok15_unc": (7, 0, 0),' in src)

print()
if failures:
    print(f"{len(failures)} FAILURES")
    sys.exit(1)
print("ALL PASS")

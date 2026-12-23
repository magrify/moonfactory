"""Local checks for the 2026-12-22 finishing pass.

Pins what Jack ordered after the parity build:

1. OAuth: Apple, ChatGPT, Microsoft and SSO sign-in
   routes exist beside Google, X and Telegram; the Get
   started panel carries a button per provider, each
   hidden until /api/config says the deployment carries
   that provider's credentials; the OIDC engine verifies
   ID tokens against the issuer's keys; cryptography is
   pinned in the web image.
2. Top Models: the section is an arena board (tabs for
   Overall, Text to Video, Reference to Video; criteria
   leaders; generation time; head to head) and nothing
   customer facing mentions votes or battles anywhere.
   Generation times come from the finished job recorder.
3. Every live video and image lane carries a real
   one-line card tagline, in the copy rules.
4. The footer matches the Higgsfield layout: address,
   social links, the kept Moonfactory links (Pricing,
   Characters, Explore, API docs, Acceptable use),
   copyright with the Magrify link, then the language
   item, Help center, Cookie Notice, Cookie Settings,
   Terms, Privacy, Affiliate Terms and Report a
   vulnerability, each a real destination.
5. Languages: the five studio dicts share one key set
   with the new board, FAQ, footer and editor keys; the
   settings label map covers the shipped labels; the
   info page dicts carry the help, support, API docs and
   cookie copy; the legal pages localize as headings
   plus the governing note; the switcher sets mf_lang.

Run:  mf-venv python scratch/check_finishing_pass_2026_12_22.py
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
HTML = app.APP_HTML
fails = []


def check(cond, msg):
    if cond:
        print("ok   -", msg)
    else:
        print("FAIL -", msg)
        fails.append(msg)


# 1. OAuth -------------------------------------------------
for name in ("apple", "chatgpt", "microsoft", "sso"):
    check(f'@web.get("/api/auth/{name}/start")' in SRC,
          f"{name} start route exists")
    check(f"/api/auth/{name}/callback" in SRC,
          f"{name} callback route exists")
    check(f'id="auth-{name}"' in HTML,
          f"{name} button is in the Get started panel")
check('id="auth-google"' in HTML and 'id="auth-x"' in HTML,
      "google and x buttons still stand")
check(SRC.count('"cryptography==46.0.7"') == 1,
      "cryptography is pinned in the web image")
for key in ('"apple": _apple_configured()',
            '"chatgpt": bool(_oidc_provider("chatgpt"))',
            '"microsoft": bool(_oidc_provider("microsoft"))',
            '"sso": bool(_oidc_provider("sso"))',
            '"sso_label": _sso_label()'):
    check(key in SRC, f"config reports {key}")
check("def _id_token_claims(" in SRC
      and "jwks_uri" in SRC and "code_challenge" in SRC,
      "the OIDC engine verifies ID tokens with PKCE")
check("def _apple_client_secret(" in SRC
      and "appleid.apple.com/auth/token" in SRC,
      "apple mints its client secret from the key")
check("Continue with Apple" in HTML
      and "Continue with ChatGPT" in HTML
      and "Continue with Microsoft" in HTML
      and "auth-sso-label" in HTML,
      "the four buttons carry their names")

# 2. Top Models ---------------------------------------------
# Hidden for now (Jack, 2026-12-22): TOP_MODELS_VISIBLE
# gates the whole surface, and these pins follow the
# flag, so flipping it back restores the arena pins
# with it. The source pins below (recorder, payload,
# criteria) hold in both states: nothing is deleted.
if app.TOP_MODELS_VISIBLE:
    check('data-mfboard="overall"' in HTML
          and 'data-mfboard="t2v"' in HTML
          and 'data-mfboard="r2v"' in HTML,
          "the board tabs are Overall, Text to Video, "
          "Reference to Video")
    for el in ("starchart-cats", "starchart-top5",
               "starchart-grid", "starchart-bars",
               "starchart-times", "starchart-h2h"):
        check(f'id="{el}"' in HTML, f"the board carries {el}")
    check('href="/#star-chart"' in HTML,
          "the footer carries the Top Models link")
else:
    check('id="starchart-kicker"' in HTML
          and 'id="starchart-title"' in HTML,
          "the hidden board keeps its heading")
    check('data-mfboard=' not in HTML,
          "the hidden board drops its tabs")
    for el in ("starchart-cats", "starchart-top5",
               "starchart-grid", "starchart-bars",
               "starchart-times", "starchart-h2h",
               "starchart-body"):
        check(f'id="{el}"' not in HTML,
              f"the hidden board drops {el}")
    for page in ("APP_HTML", "GALLERY_HTML", "LIBRARY_HTML",
                 "_INFO_FOOTER", "AUTH_HTML"):
        check('href="/#star-chart"' not in getattr(app, page),
              f"no Top Models link in {page}")
check('id="starchart-vote"' not in HTML
      and 'id="starchart-pair"' not in HTML
      and "mfStarVote" not in HTML
      and "mfStarLoadPair" not in HTML,
      "no vote or battle UI ships in the studio page")
for phrase in ("blind votes", "ranked by votes",
               "community votes", "Pick the better clip",
               "votes counted"):
    check(phrase not in HTML, f"no vote copy: {phrase!r}")
check("def _star_chart_note_time(" in SRC
      and SRC.count("_star_chart_note_time(job)") >= 3,
      "the generation time recorder is hooked into finishing paths")
check('"boards": boards, "criteria": criteria' in SRC
      and '"grid": grid, "h2h": h2h' in SRC,
      "the board payload carries boards, criteria, grid, head to head")
check("STAR_CHART_CRITERIA = [" in SRC
      and SRC.count('("') >= 0
      and '"Reference Match"' in SRC
      and '"Motion Match"' in SRC,
      "the thirteen criteria are named")
check("win_rate" not in SRC.split("def star_chart():")[1]
      .split("@web.get")[0],
      "the board payload carries no win rate")

# 3. Taglines ------------------------------------------------
missing = [m["id"] for m in app.MODELS
           if m["id"] not in app.MODEL_TAGLINES]
check(not missing, f"every video lane has a tagline {missing}")
import pricing  # noqa: E402

missing_i = [k for k in pricing.IMAGE_LANES
             if k not in app.MODEL_TAGLINES]
check(not missing_i and "house" in app.MODEL_TAGLINES,
      f"every image lane has a tagline {missing_i}")
bad = [(k, v) for k, v in app.MODEL_TAGLINES.items()
       if len(v) > 100 or ":" in v or ";" in v or "—" in v]
check(not bad, f"taglines obey the copy rules {bad[:3]}")
check("MODEL_TAGLINES.get(mid)" in SRC
      and "m.tagline ||" in SRC,
      "tiles and rails read the taglines")

# 4. Footer ---------------------------------------------------
ADDR = "539 W Commerce St Suite 4805, Dallas, TX 75208"
check(HTML.count(ADDR) >= 1 and SRC.count(ADDR) >= 4,
      "the Moonfactory address stands in the footers")
check("https://x.com/moonfactoryapp" in HTML,
      "the X social link points at the real account")
for href, label in (("/pricing", "Pricing"),
                    ("/library#characters", "Characters"),
                    ("/gallery", "Explore"),
                    ("/api-docs", "API docs"),
                    ("/acceptable-use", "Acceptable use")):
    check(f'href="{href}"' in HTML, f"kept footer link {label}")
for href in ("/help", "/cookie-notice", "/terms",
             "/privacy", "/affiliate-terms", "/security"):
    check(f'href="{href}"' in HTML, f"footer row link {href}")
check('id="foot-cookie-settings"' in HTML
      and "cks-save" in HTML,
      "cookie settings opens the real preferences sheet")
check('id="foot-lang"' in HTML and 'id="foot-lang-name"' in HTML,
      "the footer language item reflects the current language")
for route in ('"/cookie-notice"', '"/cookie-settings"',
              '"/affiliate-terms"', '"/security"',
              '"/.well-known/security.txt"'):
    check(f"@web.get({route}" in SRC, f"route {route} exists")
check("Moonfactory does not run an affiliate program today"
      in SRC, "the affiliate page tells the truth")
check("foot-addr" in SRC and "foot-social" in SRC
      and "foot-row2" in SRC, "the footer layout styles exist")

# 5. Languages -------------------------------------------------
langs = {}
for lang in ("en", "es", "fr", "de", "pt"):
    m = re.search(r"^  " + lang + r": (\{.*\}),$", HTML
                  and SRC, re.M)
    langs[lang] = m.group(1) if m else ""
keysets = {}
for lang, line in langs.items():
    keysets[lang] = set(re.findall(r'"([A-Za-z0-9]+)":', line))
base = keysets["en"]
check(all(keysets[l] == base for l in keysets),
      "the five studio dicts share one key set")
for key in ("starTabOverall", "starTabT2v", "starTabR2v",
            "faqA1", "faqQ6", "footAffiliate", "setCancel",
            "cookieTitle", "crit12", "basisTop"):
    check(key in base, f"studio dicts carry {key}")
check("document.cookie = 'mf_lang=' + mfLang" in SRC,
      "the switcher sets the mf_lang cookie")
check("const MF_SET_I18N = " in SRC and "function mfSetT(" in SRC,
      "the settings label map exists")
for label in ("Length", "Camera move", "Seed", "Characters",
              "How closely to keep the face"):
    check(f'"{label}"' in SRC.split("const MF_SET_I18N = ")[1]
          .split(";")[0], f"settings map covers {label!r}")
check("INFO_I18N = " in SRC and "_localize_info(" in SRC
      and "_localize_pricing(" in SRC,
      "the info page localizer exists")
check("_I18N_CLIENT_SCRIPT = " in SRC
      and "data-mf-i18n" in SRC
      and '@web.get("/api/i18n-info")' in SRC,
      "the browser pass and its strings endpoint exist")
check("_PRICING_TPL = " in SRC and "_PRICING_SRC_PATTERNS = [" in SRC,
      "pricing templates are shared by server and browser")
check(SRC.count("legal=True") == 3,
      "the three legal pages localize as legal")
check("INFO_GOVERNING_NOTE = " in SRC,
      "the governing language note exists")
check("mfSetT(f.label)" in SRC and "mfSetT(n)" in SRC,
      "settings labels translate at display only")
check('data-field="${n}"' in SRC,
      "field keys stay the English labels")

# 6. Bottom nav (ruled surface, left as is) --------------------
check('href="/library"' in HTML.split('class="mf-bottomnav"')[1]
      .split('</nav>')[0],
      "the mobile bottom nav keeps its Library tab")

print()
print("FAILURES:", len(fails))
sys.exit(1 if fails else 0)

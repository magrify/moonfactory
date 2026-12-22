"""Local checks for the full draft model picker (2026-11-20).

Jack's model choice rule: every model Moonfactory can offer
for drafting and prompt help is its own individually
selectable picker option under its own plain name, a pick
calls exactly that model, and a failed pick is never
silently substituted. This suite pins the whole registry in
the picker payload and in all six studio selects, the
per-provider exact routing with the provider boundary
stubbed, and the no-substitution failure shape. No Modal
calls, no network, no paid generation.

Run:  modal-venv python scratch/check_draft_models.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

KEYS = ("SILK_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY",
        "VENICE_API_KEY", "REFUSELESS_API_KEY", "MORPH_API_KEY")
for _key in KEYS:
    os.environ.pop(_key, None)

import llm_providers  # noqa: E402
import shorts  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
MODELS = llm_providers.DRAFT_MODELS
BY_ID = {m["id"]: m for m in MODELS}

# --- the registry shape ----------------------------------------------------
check(len(MODELS) == 44, f"expected 44 draft models, got {len(MODELS)}")
check(len(BY_ID) == len(MODELS), "draft model ids are unique")
# Labels are unique WITHIN each group (2026-11-21): the
# Numes free route offers some models under the same plain
# name a paid or dark route already carries in another
# group (GLM 5.3 free vs GLM 5.3 regular). The group
# heading is what separates them in the picker; a repeated
# name inside one group would be a real collision.
for g in ("free", "regular", "uncensored"):
    g_labels = [m["label"] for m in MODELS if m["group"] == g]
    check(len(set(g_labels)) == len(g_labels),
          f"draft model labels are unique in the {g} group")
groups = {}
for m in MODELS:
    groups[m["group"]] = groups.get(m["group"], 0) + 1
check(groups == {"free": 11, "regular": 9, "uncensored": 24},
      f"group sizes drifted: {groups}")
check([m["id"] for m in MODELS[:3]] == [
    "openrouter:nvidia/nemotron-3-ultra-550b-a55b:free",
    "openrouter:google/gemma-4-31b-it:free",
    "openrouter:nvidia/nemotron-3.5-lightning:free",
], "the Free Models group leads the picker with the three "
   "verified $0 OpenRouter models, in chain order")
check(all(m["group"] == "free" for m in MODELS[:3]),
      "the first three entries are the free group")
check(BY_ID[llm_providers.DRAFT_MODEL_DEFAULT]["model"]
      == "nvidia/nemotron-3-ultra-550b-a55b:free"
      and BY_ID[llm_providers.DRAFT_MODEL_DEFAULT]["label"]
      == "Nemotron 3 Ultra 550B"
      and BY_ID[llm_providers.DRAFT_MODEL_DEFAULT]["group"]
      == "free",
      "the default pick is Nemotron 3 Ultra 550B, a free "
      "model (Jack, 2026-11-21)")
check(BY_ID["gemini:gemini-3.5-flash-lite"]["model"]
      == "gemini-3.5-flash-lite",
      "Gemini 3.5 Flash Lite is a separate model, not a fold-in")
check(BY_ID["gemini:gemini-4-neon"]["model"] == "gemini-4-neon"
      and BY_ID["gemini:gemini-4-neon"]["label"]
      == "Gemini 4 Neon"
      and BY_ID["gemini:gemini-4-neon"]["provider"] == "gemini"
      and BY_ID["gemini:gemini-4-neon"]["group"] == "regular",
      "Gemini 4 Neon is its own Regular pick on the platform "
      "Gemini key (2026-11-25)")
uncensored_ids = [m["id"] for m in MODELS if m["group"] == "uncensored"]
check(uncensored_ids[:4] == [
    "venice:qwen-3-8-27b",
    "venice:deepseek-v4-1-flash-uncensored",
    "venice:gemma-4-uncensored",
    "venice:qwen-3-6-plus",
], "Jack's tier picks lead the uncensored group in his order")

# Every uncensored pick's model is registered on its provider
# record (the registry is the offer list; no invented ids).
for m in MODELS:
    if m["group"] != "uncensored":
        continue
    provider = llm_providers._provider(m["provider"])
    registered = [x["id"] for x in provider["models"]]
    check((m.get("model") or m["id"]) in registered,
          f"{m['id']} names a model its provider does not register")

# Morph: restored record, endpoint and model from the
# registry's own history, dark until its key is stored.
morph = llm_providers._provider("morph")
check(morph["base_url"] == "https://api.morphllm.com/v1",
      "morph base url is the live API host")
check(morph["key_env"] == "MORPH_API_KEY", "morph key env name")
check(morph["access"] == "key_pending",
      "morph access records the key is not in the secret yet")
check([x["id"] for x in morph["models"]]
      == ["morph-dsv41flash-abliterated"], "morph model id")

# --- the internal cost record, never rendered (Jack, 2026-11-20) ------------
# DRAFT_MODEL_PRICES stays in the codebase as an internal
# record of what the routes cost, in the exact figures of
# the 2026-11-20 LLM cost audit (USD per 1M tokens, input /
# output). Picker labels are the plain model names only:
# the per-token price strings that briefly rendered in the
# options the same day were never authorized and came out
# on Jack's order. These pins keep the record accurate and
# keep every figure out of the studio.
EXPECTED_PRICES = {
    "openrouter:anthropic/claude-sonnet-5": ("2.00", "10.00"),
    "openrouter:openai/gpt-5.5": ("5.00", "30.00"),
    "openrouter:google/gemini-3.1-pro-preview": ("2.00", "12.00"),
    "openrouter:x-ai/grok-4.7": ("2.00", "6.00"),
    "venice:llama-3.3-70b": ("0.70", "2.80"),
    "venice:z-ai-glm-5-3": ("1.75", "5.50"),
    "venice:qwen-3-8-27b": ("0.45", "3.20"),
    "venice:deepseek-v4-1-flash-uncensored": ("0.33", "1.32"),
    "venice:gemma-4-uncensored": ("0.1625", "0.50"),
    "venice:qwen-3-6-plus": ("0.625", "3.75"),
    "venice:venice-uncensored-1-2": ("0.20", "0.90"),
    "venice:venice-uncensored-role-play": ("0.50", "2.00"),
    "venice:deepseek-v4-1-flash-1017-uncensored":
        ("0.33", "1.32"),
    "venice:e2ee-deepseek-v4-1-flash-1017-abliterated":
        ("0.375", "1.50"),
    "venice:glm-5-3-flash-uncensored": ("0.165", "0.55"),
    "venice:olafangensan-glm-4.7-flash-heretic":
        ("0.07", "0.40"),
    "venice:abliteration-abliterated-model-large-v2":
        ("3.00", "5.00"),
    "venice:abliteration-abliterated-model-large-flash":
        ("1.25", "2.50"),
    "venice:aion-labs-aion-3-5": ("3.75", "7.50"),
    "venice:aion-labs-aion-3-5-mini": ("0.875", "1.75"),
    "venice:aion-labs-aion-3-0-mini": ("0.875", "1.75"),
    "refuseless:glm-5.3-abliterated": ("1.00", "2.00"),
    "refuseless:glm-5.3-flash-abliterated": ("0.12", "0.50"),
    "refuseless:deepseek-v4.1-flash-abliterated":
        ("0.12", "0.45"),
    "refuseless:deepseek-v4.1-flash-abliterated-fast":
        ("0.12", "0.45"),
    "openrouter:cognitivecomputations/"
    "dolphin-mistral-24b-venice-edition": ("0.20", "0.90"),
    "morph:morph-dsv41flash-abliterated": ("0.30", "1.20"),
    "deepseek-v4.1-flash-1017-uncensored": ("0.24", "0.90"),
    "glm-5.3-flash-uncensored": ("0.24", "1.00"),
    "kimi-k3.1-pro-uncensored": ("3.50", "8.00"),
}
check(llm_providers.DRAFT_MODEL_PRICES == EXPECTED_PRICES,
      "the internal price record matches the 2026-11-20 "
      "cost audit exactly")
check(not hasattr(llm_providers, "draft_model_option_label"),
      "no label-composing function exists to render a price")
check("per 1M tokens" not in SRC,
      "no per-token price text anywhere in the studio source")
for m in MODELS:
    check(f">{m['label']} ·" not in SRC,
          f"{m['id']} option text is the plain name, "
          "nothing appended")

# --- the picker payload ------------------------------------------------------
opts = llm_providers.draft_model_options()
check([o["id"] for o in opts] == [m["id"] for m in MODELS],
      "the payload lists every registered model individually, in order")
check(all(o["label"] == BY_ID[o["id"]]["label"] for o in opts),
      "the payload carries each model's own plain name")
check(all("option_label" not in o for o in opts),
      "the payload carries no priced option text, "
      "plain names only")
check(all(o["group"] == BY_ID[o["id"]]["group"] for o in opts),
      "the payload carries the groups")
check(all(o["configured"] is False for o in opts),
      "nothing reports configured with every key absent")

# --- every model reaches every writer surface, individually ------------------
# Exact composer re-pin (2026-12-19): the five native selects
# are gone. The studio config and the Shorts/Drama configs
# serve the one projection (asserted in the payload section
# above to list every model once, plain name, own group), and
# the composer's Enhance picker renders that projection. The
# default pick leads the projection, so the picker's initial
# selection is the default.
check(SRC.count('"draft_models": llm_providers.draft_model_options()') >= 2,
      "the studio and Shorts/Drama configs serve the one "
      "draft model projection to every form")
# Pin updated Dec 22, 2026: the exact-composer pass wrapped the
# projection in dedupePickerList; the behavior pinned here (the
# picker is built from the served projection) is unchanged.
check("ENH = dedupePickerList((c.draft_models || []).map(d =>" in SRC,
      "the composer builds its Enhance picker from the "
      "served projection")
check(opts[0]["id"] == llm_providers.DRAFT_MODEL_DEFAULT,
      "Nemotron 3 Ultra 550B, a free model, leads the served "
      "picker as the default pick")
check(all("http" not in o["label"] and ".ai" not in o["label"]
          and ".com" not in o["label"] for o in opts),
      "no picker entry carries hosting detail in its name")
for host in ("api.venice.ai", "api.refuseless.com",
             "api.morphllm.com",
             "generativelanguage.googleapis.com"):
    check(host not in SRC, f"no hosting detail in the studio: {host}")

# --- the $ tier separators (Jack, 2026-11-20) --------------------------------
# The draft picker matches the video and image pickers in
# full: inside Regular Models and Uncensored Models a
# disabled separator line carrying only $ marks heads each
# cost tier, cheapest tier first, options cost ordered
# inside their tier; the Free Models group takes no
# separators. Bands are fixed, on the audited route cost
# (input plus output USD per 1M) in the same style as the
# generation pickers' fixed bands. The two Gemini picks
# band by their paid-tier list prices (worst case; the
# key's tier is unsettled). Expected figures here are the
# test's own copy, independent of the module's tables.
GEMINI_BANDING = {
    "gemini:gemini-3.8-flash": ("0.75", "3.75"),
    "gemini:gemini-3.5-flash-lite": ("0.30", "2.50"),
    # Google's launch prices, 2026-11-18; Neon has no
    # free tier, so these are its only prices.
    "gemini:gemini-4-neon": ("3.00", "15.00"),
}
TIER_BANDS = (1.50, 4.00, 10.00)


def expected_cost(mid):
    figures = EXPECTED_PRICES.get(mid, GEMINI_BANDING.get(mid))
    if figures is None:
        return None
    return float(figures[0]) + float(figures[1])


def expected_tier(m):
    if m["group"] == "free":
        return 0
    cost = expected_cost(m["id"])
    if cost is None:
        return 0
    tier = 1
    for band in TIER_BANDS:
        if cost >= band:
            tier += 1
    return tier


for m in MODELS:
    check(llm_providers.draft_model_price_tier(m["id"])
          == expected_tier(m),
          f"{m['id']} bands in tier {expected_tier(m)}")
opts = llm_providers.draft_model_options()
check(all(o["price_tier"] == expected_tier(BY_ID[o["id"]])
          for o in opts),
      "the payload carries each model's $ tier")
# Exact composer note (2026-12-19): the $ tier separator rows
# and the cost ordering inside tiers were presentation of the
# native selects. The designed picker renders the projection
# in registry order, each row captioned with its group, and
# shows no price tiers (the no-price-text rule above). The
# tier itself stays pinned in the payload by the check just
# above and by the per-model band checks; the separator rows
# no longer exist to count.

# --- configured flags follow the keys -----------------------------------------
os.environ["VENICE_API_KEY"] = "test-venice-key"
try:
    opts = {o["id"]: o for o in llm_providers.draft_model_options()}
    check(opts["venice:qwen-3-8-27b"]["configured"] is True,
          "venice picks report configured with the venice key")
    check(opts["refuseless:glm-5.3-abliterated"]["configured"] is False,
          "refuseless picks stay dark without their key")
    check(opts["morph:morph-dsv41flash-abliterated"]["configured"]
          is False, "morph stays dark without its key")
finally:
    os.environ.pop("VENICE_API_KEY", None)

# --- a pick calls exactly that model ------------------------------------------
real_provider_chat = llm_providers._provider_chat
real_gemini_chat = llm_providers._gemini_chat
seen = {}


def fake_provider_chat(prompt, provider_id, api_key, model):
    seen.update(provider=provider_id, api_key=api_key, model=model)
    return "provider wrote this"


def fake_gemini_chat(prompt, api_key, model):
    seen.update(provider="gemini", api_key=api_key, model=model)
    return "gemini wrote this"


llm_providers._provider_chat = fake_provider_chat
llm_providers._gemini_chat = fake_gemini_chat
try:
    cases = [
        ("gemini:gemini-3.8-flash", "GEMINI_API_KEY",
         "gemini", "gemini-3.8-flash"),
        ("gemini:gemini-3.5-flash-lite", "GEMINI_API_KEY",
         "gemini", "gemini-3.5-flash-lite"),
        ("gemini:gemini-4-neon", "GEMINI_API_KEY",
         "gemini", "gemini-4-neon"),
        ("openrouter:anthropic/claude-sonnet-5",
         "OPENROUTER_API_KEY", "openrouter",
         "anthropic/claude-sonnet-5"),
        ("openrouter:cognitivecomputations/"
         "dolphin-mistral-24b-venice-edition",
         "OPENROUTER_API_KEY", "openrouter",
         "cognitivecomputations/dolphin-mistral-24b-venice-edition"),
        ("openrouter:nvidia/nemotron-3-ultra-550b-a55b:free",
         "OPENROUTER_API_KEY", "openrouter",
         "nvidia/nemotron-3-ultra-550b-a55b:free"),
        ("openrouter:google/gemma-4-31b-it:free",
         "OPENROUTER_API_KEY", "openrouter",
         "google/gemma-4-31b-it:free"),
        ("venice:qwen-3-8-27b", "VENICE_API_KEY",
         "venice", "qwen-3-8-27b"),
        ("venice:llama-3.3-70b", "VENICE_API_KEY",
         "venice", "llama-3.3-70b"),
        ("refuseless:glm-5.3-abliterated", "REFUSELESS_API_KEY",
         "refuseless", "glm-5.3-abliterated"),
        ("morph:morph-dsv41flash-abliterated", "MORPH_API_KEY",
         "morph", "morph-dsv41flash-abliterated"),
    ]
    for pick, key_env, provider_id, model_id in cases:
        os.environ[key_env] = f"test-{provider_id}-key"
        try:
            seen.clear()
            out = llm_providers.draft_text("draft this", pick)
            check(seen.get("provider") == provider_id
                  and seen.get("model") == model_id,
                  f"{pick} calls exactly {provider_id}/{model_id}")
            check(out in ("provider wrote this", "gemini wrote this"),
                  f"{pick} returns its own model's text")
        finally:
            os.environ.pop(key_env, None)

    # A failed pick raises and names the pick; nothing else
    # is called in its place.
    def broken_provider_chat(prompt, provider_id, api_key, model):
        raise RuntimeError("provider down")

    llm_providers._provider_chat = broken_provider_chat
    os.environ["REFUSELESS_API_KEY"] = "test-refuseless-key"
    try:
        try:
            llm_providers.draft_text(
                "draft this", "refuseless:glm-5.3-abliterated")
            check(False, "a failed pick must raise")
        except llm_providers.DraftModelUnavailable as exc:
            check(exc.label == "GLM 5.3 Abliterated",
                  "the failure names the failed pick")
    finally:
        os.environ.pop("REFUSELESS_API_KEY", None)
    llm_providers._provider_chat = fake_provider_chat

    # Through the prompt help writer: a failed Venice pick
    # raises even though the Gemini route is stubbed ready.
    os.environ["VENICE_API_KEY"] = "test-venice-key"
    os.environ["GEMINI_API_KEY"] = "test-gemini-key"
    llm_providers._provider_chat = broken_provider_chat
    try:
        try:
            shorts.improve_prompt("a cat", "venice:qwen-3-8-27b",
                                  "video")
            check(False, "prompt help must raise on a failed pick")
        except llm_providers.DraftModelUnavailable as exc:
            check(exc.label == "Qwen 3.8 27B",
                  "prompt help names the failed pick, no substitute")
    finally:
        os.environ.pop("VENICE_API_KEY", None)
        os.environ.pop("GEMINI_API_KEY", None)
    llm_providers._provider_chat = fake_provider_chat

    # A pick whose key is absent refuses cleanly.
    try:
        llm_providers.draft_text(
            "draft this", "morph:morph-dsv41flash-abliterated")
        check(False, "a keyless pick must refuse")
    except llm_providers.DraftModelUnavailable as exc:
        check(exc.label == "DeepSeek V4.1 Flash Abliterated",
              "the keyless morph pick refuses by name")
finally:
    llm_providers._provider_chat = real_provider_chat
    llm_providers._gemini_chat = real_gemini_chat

# --- the Clip picking chain is untouched ---------------------------------------
check(llm_providers.PICK_CHAIN == (
    ("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free"),
    ("openrouter", "google/gemma-4-31b-it:free"),
    ("openrouter", "nvidia/nemotron-3.5-lightning:free"),
), "PICK_CHAIN keeps the free only picking fallback, unchanged")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_draft_models")

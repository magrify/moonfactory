"""The studio capability registry (2026-12-19).

One source every studio surface reads: the composer, the
model pickers, the plus, the workflow suggestions, the Use
In menus and the backend create validation. It wraps the
lane data in pricing.py and the settings and input
declarations in controls.py and completes them with the
facts those two do not carry: which toggles and categories
a model belongs to, the roles its attachments play, what it
hands back, which workflows it can feed, and the workflow
layer itself, where a workflow is what the customer wants
to do and a model is only the engine that does it.

Prices are read from pricing.py, never recomputed here. A
model may sit in several workflows and several modes on one
integration: the Sonilo combined lane is one fal queue
model entry listed under Video and Audio both, and the
voice changer is one Runway entry the same way. Nothing in
this module submits, polls or charges. It describes.

The facts below were read from the providers' own docs and
schemas on 2026-12-19 (fal OpenAPI documents for the Sonilo
and Seed Audio endpoints, Kie's Suno documentation, and
Runway's API reference), the same reads the design document
in the composer repair output folder records.
"""

import controls
import pricing

ADAPTERS = {"fal": "fal_queue", "kie": "kie_tasks",
            "runway": "runway_tasks"}

# The attachment kinds the studio moves around, in the
# plural spelling controls.py declares, with the singular
# the file fields and menus use.
KINDS = ("images", "videos", "audios", "midis", "files")
KIND_SINGULAR = {"images": "image", "videos": "video",
                 "audios": "audio", "midis": "midi",
                 "files": "file"}

# What each lane hands back. A note rides where the shape
# surprises: dubbing returns a voice track and not a video,
# the Sonilo combined route returns both files at one
# price, and translation returns four files at one price.
_OUTPUTS = {
    "elevenlabs_v3": [{"kind": "audio"}],
    "seed_audio_15": [{"kind": "audio"}],
    "seed_audio_10": [{"kind": "audio"}],
    "open_suno": [{"kind": "audio"}],
    "minimax_music2": [{"kind": "audio"}],
    "suno_cover": [{"kind": "audio"}],
    "suno_extend_upload": [{"kind": "audio"}],
    "suno_add_vocals": [{"kind": "audio"}],
    "suno_add_instrumental": [{"kind": "audio"}],
    "suno_mashup": [{"kind": "audio"}],
    "suno_stems": [{"kind": "archive",
                    "note": "Every stem in one zip"}],
    "sonilo_sfx": [{"kind": "audio"}],
    "runway_sts": [{"kind": "audio"},
                   {"kind": "video",
                    "note": "A video in gives the video back"}],
    "sonilo_sfx_video": [
        {"kind": "video"},
        {"kind": "audio",
         "note": "The same track as its own file, included"}],
    "sonilo_music_video": [{"kind": "video"}],
    "sonilo_text_sfx": [{"kind": "audio"}],
    "seed_dubbing": [
        {"kind": "audio",
         "note": "A voice track timed to the video, "
                 "not a finished video"}],
    "seed_translation": [
        {"kind": "video"},
        {"kind": "audio",
         "note": "The dubbed track on its own, included"},
        {"kind": "subtitle",
         "note": "Subtitles in the new language, included"},
        {"kind": "subtitle",
         "note": "Subtitles in the first language, included"}],
    "seed_stems": [{"kind": "archive",
                    "note": "Every track in one zip"}],
    "suno_wav": [{"kind": "audio"}],
    # Catalog completeness wave (2026-12-20): the fal
    # audio lanes priced in pricing.py the same day. The
    # dubbing lane hands back the dubbed video when a
    # video went in and the new voice track beside it.
    "eleven_v4": [{"kind": "audio"}],
    "eleven_turbo25": [{"kind": "audio"}],
    "eleven_music25": [{"kind": "audio"}],
    "eleven_sfx_v3": [{"kind": "audio"}],
    "eleven_voice_changer": [{"kind": "audio"}],
    "eleven_isolation": [{"kind": "audio"}],
    "eleven_dubbing": [
        {"kind": "video"},
        {"kind": "audio",
         "note": "The dubbed track on its own, included"}],
    "stable_audio25": [{"kind": "audio"}],
    "lyria35": [{"kind": "audio"}],
    "lyria3_pro": [{"kind": "audio"}],
    "lyria3_clip": [{"kind": "audio"}],
    "lyria2": [{"kind": "audio"}],
    "minimax_music26": [{"kind": "audio"}],
    "minimax_speech28_hd": [{"kind": "audio"}],
    "ace_step": [{"kind": "audio"}],
    "cassetteai_music": [{"kind": "audio"}],
}

# Modes, audio categories and lab names per lane. A lane
# with two modes is one entry surfaced in both toggles.
_META = {
    "elevenlabs_v3": {"lab": "ElevenLabs", "modes": ["audio"],
                      "categories": ["voice"]},
    "seed_audio_15": {"lab": "ByteDance", "modes": ["audio"],
                      "categories": ["music", "voice",
                                     "sound_effects"]},
    "seed_audio_10": {"lab": "ByteDance", "modes": ["audio"],
                      "categories": ["music", "voice",
                                     "sound_effects"]},
    "open_suno": {"lab": "Suno", "modes": ["audio"],
                  "categories": ["music"]},
    "minimax_music2": {"lab": "MiniMax", "modes": ["audio"],
                       "categories": ["music"]},
    "suno_cover": {"lab": "Suno", "modes": ["audio"],
                   "categories": ["remix"]},
    "suno_extend_upload": {"lab": "Suno", "modes": ["audio"],
                           "categories": ["remix"]},
    "suno_add_vocals": {"lab": "Suno", "modes": ["audio"],
                        "categories": ["remix"]},
    "suno_add_instrumental": {"lab": "Suno", "modes": ["audio"],
                              "categories": ["remix"]},
    "suno_mashup": {"lab": "Suno", "modes": ["audio"],
                    "categories": ["remix"]},
    "suno_stems": {"lab": "Suno", "modes": ["audio"],
                   "categories": ["remix"], "stem_kind": "extracted"},
    "sonilo_sfx": {"lab": "Sonilo", "modes": ["video", "audio"],
                   "categories": ["sound_effects"]},
    "runway_sts": {"lab": "Runway", "modes": ["video", "audio"],
                   "categories": ["voice"]},
    "sonilo_sfx_video": {"lab": "Sonilo",
                         "modes": ["video", "audio"],
                         "categories": ["sound_effects"]},
    "sonilo_music_video": {"lab": "Sonilo",
                           "modes": ["video", "audio"],
                           "categories": ["sound_effects"]},
    "sonilo_text_sfx": {"lab": "Sonilo", "modes": ["audio"],
                        "categories": ["sound_effects"]},
    "seed_dubbing": {"lab": "ByteDance",
                     "modes": ["video", "audio"],
                     "categories": ["voice"]},
    "seed_translation": {"lab": "ByteDance",
                         "modes": ["video", "audio"],
                         "categories": ["voice"]},
    "seed_stems": {"lab": "ByteDance", "modes": ["audio"],
                   "categories": ["remix"],
                   "stem_kind": "regenerated"},
    "suno_wav": {"lab": "Suno", "modes": [], "categories": []},
    "eleven_v4": {"lab": "ElevenLabs", "modes": ["audio"],
                  "categories": ["voice"]},
    "eleven_turbo25": {"lab": "ElevenLabs", "modes": ["audio"],
                       "categories": ["voice"]},
    "eleven_music25": {"lab": "ElevenLabs", "modes": ["audio"],
                       "categories": ["music"]},
    "eleven_sfx_v3": {"lab": "ElevenLabs", "modes": ["audio"],
                      "categories": ["sound_effects"]},
    "eleven_voice_changer": {"lab": "ElevenLabs",
                             "modes": ["video", "audio"],
                             "categories": ["voice"]},
    "eleven_isolation": {"lab": "ElevenLabs", "modes": ["audio"],
                         "categories": ["voice"]},
    "eleven_dubbing": {"lab": "ElevenLabs",
                       "modes": ["video", "audio"],
                       "categories": ["voice"]},
    "stable_audio25": {"lab": "Stability AI", "modes": ["audio"],
                       "categories": ["music", "sound_effects"]},
    "lyria35": {"lab": "Google", "modes": ["audio"],
                "categories": ["music"]},
    "lyria3_pro": {"lab": "Google", "modes": ["audio"],
                   "categories": ["music"]},
    "lyria3_clip": {"lab": "Google", "modes": ["audio"],
                    "categories": ["music"]},
    "lyria2": {"lab": "Google", "modes": ["audio"],
               "categories": ["music"]},
    "minimax_music26": {"lab": "MiniMax", "modes": ["audio"],
                        "categories": ["music"]},
    "minimax_speech28_hd": {"lab": "MiniMax", "modes": ["audio"],
                            "categories": ["voice"]},
    "ace_step": {"lab": "ACE-Step", "modes": ["audio"],
                 "categories": ["music"]},
    "cassetteai_music": {"lab": "CassetteAI", "modes": ["audio"],
                         "categories": ["music"]},
}

# The role each attachment kind plays on a lane, in the
# customer's words. A lane missing here takes the plain
# default for the kind.
_DEFAULT_ROLES = {"images": "Reference image",
                  "videos": "Reference video",
                  "audios": "Reference audio",
                  "midis": "Melody file",
                  "files": "File"}
_ROLES = {
    "suno_cover": {"audios": "Song to cover"},
    "suno_extend_upload": {"audios": "Song to extend"},
    "suno_add_vocals": {"audios": "Song to sing over"},
    "suno_add_instrumental": {"audios": "Song to build on"},
    "suno_mashup": {"audios": "Songs to mash up"},
    "suno_stems": {"audios": "Song to split"},
    "seed_stems": {"audios": "Recording to split"},
    "sonilo_sfx": {"videos": "Video to add sound to"},
    "sonilo_sfx_video": {"videos": "Video to add sound to"},
    "sonilo_music_video": {"videos": "Video to score"},
    "runway_sts": {"audios": "Recording to convert",
                   "videos": "Video to convert"},
    "seed_dubbing": {"videos": "Video to dub",
                     "audios": "Voice reference"},
    "seed_translation": {"videos": "Video to translate",
                         "files": "Subtitle file"},
    "open_suno": {"midis": "Melody file"},
    "eleven_voice_changer": {"audios": "Recording to convert"},
    "eleven_isolation": {"audios": "Recording to clean up",
                         "videos": "Video to clean up"},
    "eleven_dubbing": {"videos": "Video to dub",
                       "audios": "Recording to dub"},
    "lyria35": {"images": "Picture to write music for"},
    "lyria3_pro": {"images": "Picture to write music for"},
    "lyria3_clip": {"images": "Picture to write music for"},
}

# Provider limits that are not billing facts: the longest
# input the provider documents, kept apart from the hold so
# the product never promises a length the provider page
# contradicts.
_LIMITS = {
    "sonilo_sfx": {"input_video_seconds": 480},
    "sonilo_sfx_video": {"input_video_seconds": 180},
    "sonilo_music_video": {"input_video_seconds": 360},
    "seed_dubbing": {"input_video_seconds": 360},
    "seed_translation": {"input_video_seconds": 360},
    "seed_stems": {"input_audio_seconds": 360},
    "open_suno": {"input_video_seconds": 241,
                  "midi_models": ["V6_1", "V6_1_WILD", "V6_WILD"]},
}

# Known gaps the registry states instead of hiding: a
# capability the provider documents that Moonfactory has
# not wired, named so a missing feature is never mistaken
# for a provider limit.
_KNOWN_GAPS = {
    "minimax_speech28_hd": [
        "The endpoint takes a voice pick from MiniMax's "
        "own voice list; the lane speaks in the endpoint's "
        "default voice until that list is wired as a picker"],
    "seed_translation": [
        "Glossaries ride the endpoint but need a term list "
        "editor the studio does not have yet"],
    "sonilo_music_video": [
        "The soundtrack payload shape is read from the "
        "provider's pages and stays payload unverified "
        "until a funded job runs"],
}


def slots(lane_id):
    """The attachment slots one lane declares, in the
    registry shape: kind, role, whether the workflow cannot
    run without it, the most it takes, and the rule that one
    kind at a time applies. Read from the same controls
    declaration the create path validates against, so the
    two can never disagree."""
    entry = controls.audio_entry(lane_id) or {}
    decl = entry.get("inputs") or {}
    out = []
    for kind in decl.get("references") or ():
        slot = {"kind": kind,
                "role": (_ROLES.get(lane_id) or {}).get(
                    kind, _DEFAULT_ROLES[kind]),
                "required": False,
                "max_count": decl.get(f"max_{kind}")}
        minimum = decl.get(f"min_{kind}")
        if minimum:
            slot["required"] = True
            slot["min_count"] = minimum
        out.append(slot)
    if decl.get("min_total"):
        for slot in out:
            slot["required_any"] = True
    return {"slots": out,
            "total_max": decl.get("reference_total"),
            "exclusive": bool(decl.get("exclusive_refs")),
            "min_total": decl.get("min_total")}


def model_entry(lane_id):
    """One model in the registry shape: the engine, where
    it may appear, what it takes, what it hands back, its
    settings, its price read from pricing, and the
    workflows its outputs can feed."""
    lane = pricing.AUDIO_LANES[lane_id]
    meta = _META.get(lane_id) or {}
    entry = controls.audio_entry(lane_id) or {}
    mine = slots(lane_id)
    result = {
        "id": lane_id,
        "label": lane["label"],
        "lab": meta.get("lab") or lane["provider"],
        "provider": lane["provider"],
        "endpoint": lane["endpoint"],
        "adapter": ADAPTERS.get(lane["provider"]),
        "modes": list(meta.get("modes") or ["audio"]),
        "categories": list(meta.get("categories") or []),
        "inputs": mine,
        "outputs": _OUTPUTS.get(lane_id) or [{"kind": "audio"}],
        "settings": [c["id"] for c in entry.get("controls") or ()],
        "pricing": {"unit": lane["unit"],
                    "raw_cents": lane["raw_cents"],
                    "utility": bool(lane.get("utility"))},
        "limits": dict(_LIMITS.get(lane_id) or {}),
        "prompt_max": entry.get("prompt_max"),
        "known_gaps": list(_KNOWN_GAPS.get(lane_id) or []),
    }
    if meta.get("stem_kind"):
        result["stem_kind"] = meta["stem_kind"]
    return result


def models():
    return [model_entry(lane_id) for lane_id in pricing.AUDIO_LANES]


# --- Workflows -------------------------------------------------
# A workflow is what the customer wants to do. Its models
# are the engines that can do it, in picker order, the
# first being the one the composer recommends before any
# attachment argues for another. Slots at the workflow
# level are the union of its models' slots; the model entry
# narrows them. Audio workflows carry one of the four
# categories Jack named. Workflows with two modes are the
# same single entry surfaced in both toggles.

WORKFLOWS = [
    {"id": "make_song", "title": "Make a song",
     "modes": ["audio"], "category": "music",
     "output_kind": "audio",
     "models": ["open_suno", "minimax_music2",
                "minimax_music26", "lyria35", "lyria3_pro",
                "lyria3_clip", "lyria2", "eleven_music25",
                "ace_step", "cassetteai_music",
                "stable_audio25"],
     "suggest_when": ["images", "audios", "midis"]},
    {"id": "score_scene", "title": "Compose a scene",
     "modes": ["audio"], "category": "music",
     "output_kind": "audio",
     "models": ["seed_audio_15", "seed_audio_10"],
     "suggest_when": ["images", "audios"]},
    {"id": "speak_text", "title": "Speak text",
     "modes": ["audio"], "category": "voice",
     "output_kind": "audio",
     "models": ["elevenlabs_v3", "eleven_v4",
                "eleven_turbo25", "minimax_speech28_hd"],
     "suggest_when": []},
    {"id": "voice_scene", "title": "Voice a scene",
     "modes": ["audio"], "category": "voice",
     "output_kind": "audio",
     "models": ["seed_audio_15", "seed_audio_10"],
     "suggest_when": ["images", "audios"]},
    {"id": "change_voice", "title": "Change the voice",
     "modes": ["video", "audio"], "category": "voice",
     "output_kind": "audio",
     "models": ["runway_sts", "eleven_voice_changer"],
     "suggest_when": ["audios", "videos"]},
    {"id": "dub_video", "title": "Dub a video",
     "modes": ["video", "audio"], "category": "voice",
     "output_kind": "audio",
     "models": ["seed_dubbing", "eleven_dubbing"],
     "suggest_when": ["videos"]},
    {"id": "translate_video", "title": "Translate a video",
     "modes": ["video", "audio"], "category": "voice",
     "output_kind": "video",
     "models": ["seed_translation"],
     "suggest_when": ["videos"]},
    {"id": "sound_for_video", "title": "Add sound to a video",
     "modes": ["video", "audio"], "category": "sound_effects",
     "output_kind": "video",
     "models": ["sonilo_sfx_video", "sonilo_sfx"],
     "suggest_when": ["videos"]},
    {"id": "soundtrack_video", "title": "Score a video",
     "modes": ["video", "audio"], "category": "sound_effects",
     "output_kind": "video",
     "models": ["sonilo_music_video"],
     "suggest_when": ["videos"]},
    {"id": "sound_from_words", "title": "Sound from words",
     "modes": ["audio"], "category": "sound_effects",
     "output_kind": "audio",
     "models": ["sonilo_text_sfx", "eleven_sfx_v3",
                "stable_audio25"], "suggest_when": []},
    {"id": "sound_scene", "title": "Sound a scene",
     "modes": ["audio"], "category": "sound_effects",
     "output_kind": "audio",
     "models": ["seed_audio_15", "seed_audio_10"],
     "suggest_when": ["images", "audios"]},
    {"id": "cover_song", "title": "Cover a song",
     "modes": ["audio"], "category": "remix",
     "output_kind": "audio",
     "models": ["suno_cover"], "suggest_when": ["audios"]},
    {"id": "extend_song", "title": "Extend a song",
     "modes": ["audio"], "category": "remix",
     "output_kind": "audio",
     "models": ["suno_extend_upload"],
     "suggest_when": ["audios"]},
    {"id": "add_vocals", "title": "Add vocals",
     "modes": ["audio"], "category": "remix",
     "output_kind": "audio",
     "models": ["suno_add_vocals"], "suggest_when": ["audios"]},
    {"id": "add_instrumental", "title": "Add instrumental",
     "modes": ["audio"], "category": "remix",
     "output_kind": "audio",
     "models": ["suno_add_instrumental"],
     "suggest_when": ["audios"]},
    {"id": "mashup_songs", "title": "Mash up two songs",
     "modes": ["audio"], "category": "remix",
     "output_kind": "audio",
     "models": ["suno_mashup"], "suggest_when": ["audios"]},
    {"id": "split_stems", "title": "Split stems",
     "modes": ["audio"], "category": "remix",
     "output_kind": "archive",
     "models": ["suno_stems", "seed_stems"],
     "suggest_when": ["audios"],
     "note": "Suno lifts the tracks out of the song. "
             "Seed Audio makes its tracks again, so they "
             "sound close but are not the original parts."},
]

WORKFLOW_BY_ID = {w["id"]: w for w in WORKFLOWS}

CATEGORIES = [
    {"id": "music", "label": "Music"},
    {"id": "voice", "label": "Voice"},
    {"id": "sound_effects", "label": "Sound effects"},
    {"id": "remix", "label": "Remix"},
]


def workflow_slots(workflow):
    """The union of a workflow's models' slots, stated once
    at the workflow level: a kind any model accepts, with
    the widest counts any model allows."""
    union = {}
    for lane_id in workflow["models"]:
        for slot in slots(lane_id)["slots"]:
            cur = union.get(slot["kind"])
            if cur is None:
                union[slot["kind"]] = dict(slot)
                continue
            if slot.get("max_count") is None \
                    or (cur.get("max_count") is not None
                        and slot["max_count"] > cur["max_count"]):
                cur["max_count"] = slot.get("max_count")
            if slot.get("required"):
                cur["required"] = True
    return [union[kind] for kind in KINDS if kind in union]


def workflow_public(workflow):
    out = dict(workflow)
    out["slots"] = workflow_slots(workflow)
    return out


def workflows_public():
    return [workflow_public(w) for w in WORKFLOWS]


def accepts(workflow, kind):
    return any(slot["kind"] == kind
               for slot in workflow_slots(workflow))


def recommend(workflow, attached_kinds):
    """The model the composer recommends for a workflow
    given what is attached: the first of the workflow's
    models whose slots take every attached kind, or the
    workflow's first model when none takes them all. A
    recommendation is only ever a suggestion the customer
    sees picked in the open. Nothing here swaps a model
    behind a create: the create path validates the model
    the customer actually picked."""
    attached = set(attached_kinds or ())
    for lane_id in workflow["models"]:
        kinds = {slot["kind"] for slot in slots(lane_id)["slots"]}
        if attached <= kinds:
            return lane_id
    return workflow["models"][0]


def use_in_for(asset_kind, has_midi=False):
    """The workflows an asset can flow into: every workflow
    with a slot that takes the asset's kind, plus, for an
    asset carrying an extracted MIDI file, the workflows
    that take a melody file. Grouped by the registry, in
    workflow order."""
    out = []
    for workflow in WORKFLOWS:
        if accepts(workflow, asset_kind):
            out.append(workflow["id"])
        elif has_midi and accepts(workflow, "midis"):
            out.append(workflow["id"])
    return out


def downstream_of(lane_id):
    """The workflows one model's outputs can feed, computed
    from its output kinds against the workflow slots."""
    out = []
    for output in _OUTPUTS.get(lane_id) or []:
        for workflow_id in use_in_for(output["kind"]):
            if workflow_id not in out:
                out.append(workflow_id)
    return out


# --- Chains ----------------------------------------------------
# A chain is a goal that honestly takes two generations.
# Each step is a normal audio job with its own charge. The
# parent's price is the sum of the step quotes, shown and
# confirmed before step one runs. A step that binds to an
# earlier step's result takes that job's delivered file
# address, the public provider address the step's own
# settle recorded, never a re upload.

CHAINS = {
    "split_extend": {
        "title": "Split stems, then extend one",
        "category": "remix",
        "steps": [
            {"lane": "suno_stems", "title": "Split the stems",
             "bind": None},
            {"lane": "suno_extend_upload",
             "title": "Extend the first stem",
             "bind": {"from_step": 0, "kind": "audios"}},
        ],
    },
    "song_cover": {
        "title": "Make a song, then cover it",
        "category": "music",
        "steps": [
            {"lane": "open_suno", "title": "Make the song",
             "bind": None},
            {"lane": "suno_cover", "title": "Cover the song",
             "bind": {"from_step": 0, "kind": "audios"}},
        ],
    },
}

CHAIN_WORKFLOWS = [
    {"id": "chain_split_extend", "title": "Split, then extend",
     "modes": ["audio"], "category": "remix",
     "output_kind": "audio", "chain": "split_extend",
     "models": [], "suggest_when": ["audios"]},
    {"id": "chain_song_cover", "title": "Song, then cover",
     "modes": ["audio"], "category": "music",
     "output_kind": "audio", "chain": "song_cover",
     "models": [], "suggest_when": []},
]


def chains_public():
    out = []
    for chain_id, chain in CHAINS.items():
        out.append({"id": chain_id, "title": chain["title"],
                    "category": chain["category"],
                    "steps": [{"lane": step["lane"],
                               "title": step["title"]}
                              for step in chain["steps"]]})
    return out


def config_section():
    """What /api/config serves from the registry: every
    model, every workflow (chains included as workflows
    with a chain id and no models), and the categories.
    The public shape is built from a whitelist: a supplier
    name, a route, an endpoint and a raw price never ride
    it, the same rule the rest of the config keeps."""
    models_out = []
    for entry in models():
        # The public shape carries the customer price of one
        # unit, the same figure the audio shelf serves, and
        # never the raw provider figure.
        pricing_view = dict(entry["pricing"])
        pricing_view.pop("raw_cents", None)
        pricing_view["price_cents"] = pricing.audio_lane_charge_cents(
            entry["id"], 1.0)
        models_out.append({
            "id": entry["id"],
            "label": entry["label"],
            "modes": entry["modes"],
            "categories": entry["categories"],
            "inputs": entry["inputs"],
            "outputs": entry["outputs"],
            "pricing": pricing_view,
            "stem_kind": entry.get("stem_kind"),
            "prompt_max": entry.get("prompt_max"),
            # The one follow up whose route the card needs:
            # a finished song on the task based lanes can be
            # converted to WAV, stated as a plain capability
            # and never as a supplier name.
            "wav_available": entry["adapter"] == "kie_tasks",
        })
    workflows_out = workflows_public()
    for chain_workflow in CHAIN_WORKFLOWS:
        entry = dict(chain_workflow)
        entry["slots"] = []
        workflows_out.append(entry)
    return {"registry_models": models_out,
            "workflows": workflows_out,
            "audio_categories": CATEGORIES,
            "chains": chains_public()}

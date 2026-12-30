"""Shared model settings for Moonfactory.

One small delta overlay beside the lane tables that already
own lengths, sizes, prices and submit builders. A lane with
no entry here behaves as it does today, apart from an empty
settings list in the served config and an empty settings
object on a new job. Later waves add one verified family
at a time, and a setting is only
sellable when the exact wired route documents it, the
builder sends it and the price covers it.

This module imports only the standard library. The app
passes lane, size, mode, plan and media facts in, so the
schema can be tested without the web app. Private submit
and billing records never leave the server. The served
shape is built from an allowlist, never copied and trimmed.

The shipped config key named controls already carries the
Kling 4.0 and PixVerse V7 shape and sound choices, so the
shared scalar fields ride beside it as control_fields.
Requests carry one controls object. The older seed and
negative_prompt fields keep working on a lane only when
that lane declares them.
"""

import math
import re

CONTROLS_VERSION = 1

# Lane id to {"controls": (record, ...)}. Records are a tuple
# with an id in each one, so a duplicate id is a test failure
# instead of a silent overwrite.
def _seed(builder, maximum=None, resolutions=None, modes=None):
    record = {
        "id": "seed", "type": "int", "label": "Seed",
        "help": "Enter any number to lock the result. "
                "The same number with the same prompt and "
                "settings gives the same result again. "
                "Leave it blank and every run is random.",
        "optional": True, "min": 0, "legacy": "seed",
        "billing": {"kind": "included"},
        "submit": {"builder": builder, "field": "seed"},
    }
    if maximum is not None:
        record["max"] = maximum
    if resolutions:
        record["resolutions"] = resolutions
    if modes:
        record["modes"] = modes
    return record


def _sound(builder, field="generate_audio", variant=False,
           resolutions=None):
    record = {
        "id": "audio", "type": "toggle", "label": "Model sound",
        "help": "Turn it off for a silent clip from the model.",
        "group": "sound", "default": True, "send_default": True,
        "billing": {"kind": "variant" if variant else "included"},
        "submit": {"builder": builder, "field": field},
    }
    if resolutions:
        record["resolutions"] = resolutions
    return record


def _filtered_sound(resolutions=None):
    record = {
        "id": "allow_audio_filtered", "type": "toggle",
        "label": "Allow filtered sound",
        "help": "Leave it off unless you want a clip whose sound may be filtered.",
        "group": "sound", "default": False, "send_default": True,
        "billing": {"kind": "included"},
        "submit": {"builder": "unifically",
                   "field": "allow_audio_filtered"},
    }
    if resolutions:
        record["resolutions"] = resolutions
    return record


def _negative(builder, maximum):
    return {
        "id": "negative_prompt", "type": "text",
        "label": "Anything to avoid", "optional": True,
        "max_chars": maximum, "legacy": "negative_prompt",
        "gate_text": True, "billing": {"kind": "included"},
        "submit": {"builder": builder, "field": "negative_prompt"},
    }


def _camera_fixed(builder="unifically"):
    return {
        "id": "camera_fixed", "type": "toggle",
        "label": "Keep the camera still", "group": "camera",
        "default": False, "send_default": True,
        "billing": {"kind": "included"},
        "submit": {"builder": builder, "field": "camera_fixed"},
    }


def _optimizer():
    return {"id": "prompt_optimizer", "type": "toggle",
            "label": "Let the model improve the prompt",
            "default": True, "send_default": True,
            "billing": {"kind": "included"},
            "submit": {"builder": "unifically",
                       "field": "prompt_optimizer"}}


def _expansion(resolutions=None):
    record = {"id": "prompt_expansion", "type": "select",
              "label": "Prompt expansion", "optional": True,
              "options": (("disabled", "Off"),
                          ("balanced", "Balanced"),
                          ("quality", "Best quality")),
              "billing": {"kind": "included"},
              "submit": {"builder": "unifically",
                         "field": "prompt_expansion"}}
    if resolutions:
        record["resolutions"] = resolutions
    return record


def _expand_toggle(builder="spicyapi"):
    return {"id": "prompt_expansion", "type": "toggle",
            "label": "Let the model expand the prompt",
            "default": False, "send_default": True,
            "billing": {"kind": "included"},
            "submit": {"builder": builder,
                       "field": "enable_prompt_expansion"}}


def _supplied_audio():
    return {"id": "supplied_audio", "type": "text",
            "label": "Sound file link", "group": "sound",
            "help": "Paste a WAV or MP3 link for timing.",
            "optional": True, "max_chars": 2048,
            "chain": "refuse_chained",
            "billing": {"kind": "included"},
            "submit": {"builder": "spicyapi", "field": "audio_url"}}


def _preset():
    return {"id": "preset", "type": "select", "label": "Look",
            "optional": True,
            "options": (("tuned", "Tuned"), ("original", "Original")),
            "billing": {"kind": "included"},
            "submit": {"builder": "spicyapi", "field": "preset"}}


def _format(builder, values):
    return {"id": "file_format", "type": "select",
            "label": "File format", "optional": True,
            "options": tuple((v, v.upper()) for v in values),
            "billing": {"kind": "included"},
            "submit": {"builder": builder, "field": "output_format"}}


def _steps(builder, maximum=50):
    return {"id": "steps", "type": "int", "label": "Steps",
            "help": "Leave it empty for the model choice.",
            "optional": True, "min": 1, "max": maximum,
            "billing": {"kind": "included"},
            "submit": {"builder": builder, "field": "steps"}}


def _enhance(builder, field="enhance_prompt"):
    return {"id": "improve_prompt", "type": "toggle",
            "label": "Let the model improve the prompt",
            "default": False, "send_default": True,
            "billing": {"kind": "included"},
            "submit": {"builder": builder, "field": field}}


def _prompt_toggle(builder, field, default=False, variant=False,
                   label="Let the model expand the prompt"):
    return {"id": "expand_prompt", "type": "toggle", "label": label,
            "default": default, "send_default": True,
            "billing": {"kind": "variant" if variant else "included"},
            "submit": {"builder": builder, "field": field}}


def _pixels(cid, label, maximum):
    return {"id": cid, "type": "int", "label": label,
            "help": "Pick both exact sides or leave both empty.",
            "optional": True, "min": 256, "max": maximum,
            "billing": {"kind": "included"},
            "submit": {"builder": "spicyapi", "field": cid}}


# GPT Image 2.6 2K medium sizes, the same fifteen ratios
# pricing carries as dynamically quoted sizes. This module
# imports only the standard library, so the tuple is spelled
# here too and a check pins the two copies equal. Every
# setting below is restricted to these sizes, so the static
# square lane keeps the empty settings it always had.
_GPT_IMAGE_26_2K_SIZES = tuple(
    f"2K-{aspect}" for aspect in (
        "1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3",
        "21:9", "9:21", "2:1", "1:2", "3:1", "1:3", "5:4",
        "4:5"))


def _gpt_image_26_controls():
    sizes = _GPT_IMAGE_26_2K_SIZES
    return (
        {"id": "quality", "type": "select", "label": "Quality",
         "default": "medium", "send_default": True,
         "options": (("medium", "Medium"),), "sizes": sizes,
         "billing": {"kind": "included"},
         "submit": {"builder": "spicyapi", "field": "quality"}},
        {"id": "reasoning", "type": "select",
         "label": "Planning before drawing", "optional": True,
         "help": "Leave it empty for the model choice.",
         "options": (("low", "Light"), ("medium", "Medium"),
                     ("high", "Deep")),
         "sizes": sizes, "billing": {"kind": "included"},
         "submit": {"builder": "spicyapi",
                    "field": "reasoning_effort"}},
        {"id": "background", "type": "select", "label": "Background",
         "optional": True,
         "help": "Leave it empty for the model choice.",
         "options": (("auto", "Automatic"),
                     ("transparent", "Transparent"),
                     ("opaque", "Solid")),
         "sizes": sizes, "billing": {"kind": "included"},
         "submit": {"builder": "spicyapi", "field": "background"}},
        {"id": "file_format", "type": "select", "label": "File format",
         "optional": True,
         "options": (("png", "PNG"), ("jpeg", "JPEG"),
                     ("webp", "WEBP")),
         "sizes": sizes, "billing": {"kind": "included"},
         "submit": {"builder": "spicyapi",
                    "field": "output_format"}},
    )


# Video wave A, read from the exact wired routes on
# 2026-12-15. Inputs name only media the studio may offer
# and the validator may sell. Counts stay in the lane cap
# table in the app, so config has one count authority.
# A lane in this table is strict about the older seed and
# negative fields. Unpriced media is absent, never a menu
# item with a guessed price.
VIDEO_CONTROLS = {
    "wan3": {"controls": (_seed("framehush"),),
             "inputs": {"end_frame": True,
                        "references": ("images", "audios")}},
    "wan3_prime": {"controls": (), "inputs": {}},
    "happywan": {"controls": (_seed("framehush"),),
                 "inputs": {"end_frame": True,
                            "references": ("images", "videos",
                                           "audios")}},
    # HappyWan Spicy (2026-12-22): SpicyAPI's schemas for
    # this family carry generate_audio (default true) and a
    # seed from 0 to 2,147,483,647 (its API pages, read
    # 2026-12-22); the sound pick and the seed ride the
    # supplier's own fields through the spicyapi builder.
    "happywan_spicy": {"controls": (_sound("spicyapi"),
                                    _seed("spicyapi", 2147483647)),
                       "inputs": {"end_frame": True,
                                  "references": ("images", "videos",
                                                 "audios")}},
    "happywan_prime": {
        "controls": (_sound("fal", "audio"),),
        "inputs": {"end_frame": True,
                   "references": ("images", "videos", "audios")}},
    "flux31_video": {"controls": (),
                     "inputs": {"references": ("images", "videos",
                                               "audios"),
                                "reference_total": 8}},
    "flux31_video_fast": {"controls": (),
                          "inputs": {"references": ("images",
                                                    "videos",
                                                    "audios"),
                                     "reference_total": 8}},
    "wan_motion": {"controls": (
        {"id": "adapt_motion", "type": "toggle",
         "label": "Adapt the motion to the subject",
         "default": True, "send_default": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "adapt_motion"}},
        _seed("fal")), "inputs": {}},
    "seedance": {"controls": (_seed("framehush"),),
                 "inputs": {"end_frame": True,
                            "references": ("images", "audios")}},
    "seedance2": {
        "controls": (_sound(("beatapi", "unifically")),
                     _seed(("beatapi", "unifically"))),
        "inputs": {"end_frame": True,
                   "references": ("images", "videos", "audios")}},
    "seedance2_fast": {
        "controls": (_sound("unifically"), _seed("unifically")),
        "inputs": {"end_frame": True,
                   "references": ("images", "videos", "audios")}},
    "seedance2_mini": {
        "controls": (_sound("unifically"), _seed("unifically")),
        "inputs": {"end_frame": True,
                   "references": ("images", "videos", "audios")}},
    # Seedance 2.6 pair (2026-12-18): BeatAPI's own docs
    # define generate_audio and seed for both models, so
    # the sound toggle and the seed ride the beatapi
    # builder; counts stay in the app's lane cap table.
    # Domination wave 1 (2026-12-28): the FrameHush
    # channels #60/#58 that now serve the flagship's text
    # and reference modes and Flash's 720p/1080p tiers
    # document a generate_audio field too (signed-in
    # capture, 2026-12-22), so the sound toggle rides the
    # framehush builder as well. No seed field is
    # documented on those channels, so the seed stays on
    # the beatapi builder and is scoped to the shapes
    # BeatAPI still serves: the flagship's image and
    # video modes, and Flash's 480p tier. Outside those
    # shapes the pick refuses plainly at create time
    # instead of riding a job the FrameHush submit would
    # reject.
    "seedance26": {
        "controls": (_sound(("beatapi", "framehush")),
                     _seed("beatapi", modes=("image", "video"))),
        "inputs": {"end_frame": True,
                   "references": ("images", "videos", "audios")}},
    "seedance26_flash": {
        "controls": (_sound(("beatapi", "framehush")),
                     _seed("beatapi", resolutions=("480p",))),
        "inputs": {"end_frame": True,
                   "references": ("images", "videos", "audios")}},
    "seedance25_flash": {
        "controls": (_sound(("unifically", "vidlab")),
                     _seed(("unifically", "vidlab"), 2147483647)),
        "inputs": {"end_frame": True,
                   "references": ("images", "videos", "audios"),
                   "reference_total": 20}},
    "seedance25_boost": {
        "controls": (_sound("vidlab"),),
        "inputs": {"end_frame": True,
                   "references": ("images", "videos", "audios")}},
    # Catalog expansion (2026-12-22): six VidLab lanes from
    # the captured VidLab catalog (GET /v1/models, audit
    # capture of 2026-12-21). Control and input sets mirror
    # each model's published parameter set exactly.
    "wan4_preview": {
        "controls": (_sound("vidlab"),),
        "inputs": {"end_frame": True,
                   "references": ("images", "videos", "audios")}},
    "wan4_prime": {
        "controls": (_sound("vidlab"),),
        "inputs": {"end_frame": True,
                   "references": ("images", "videos", "audios")}},
    "seedance25_priority": {
        "controls": (_sound("vidlab"),),
        "inputs": {"end_frame": True,
                   "references": ("images", "videos", "audios")}},
    "wan27_r2v": {"controls": (_negative("vidlab", 500),
                               _seed("vidlab")),
                  "inputs": {"references": ("images", "videos")}},
    "gemini_omni": {"controls": (_seed("vidlab"),),
                    "inputs": {"references": ("images",)}},
    "vidu_q4_preview": {"controls": (_seed("vidlab"),),
                        "inputs": {"references": ("images",)}},
    "seedance15pro": {"controls": (_seed("vidlab"),), "inputs": {}},
    "seedance10pro_fast": {
        "controls": (_camera_fixed(), _seed("unifically")),
        "inputs": {}},
    "seedance10": {
        "controls": (_camera_fixed(), _seed("unifically")),
        "inputs": {}},
    "seedance10_pro": {
        "controls": (_camera_fixed(), _seed("unifically")),
        "inputs": {"end_frame": True}},
    "wan25": {"controls": (_negative("vidlab", 5000),
                           _seed("vidlab")), "inputs": {}},
    "wan26": {"controls": (_negative("vidlab", 5000),
                           _seed("vidlab")), "inputs": {}},
    "wan26_flash": {
        "controls": (_sound("vidlab", variant=True),
                     _negative("vidlab", 5000), _seed("vidlab")),
        "inputs": {}},
    "wan27": {"controls": (
        _negative("unifically", 500),
        {"id": "prompt_extend", "type": "toggle",
         "label": "Let the model expand the prompt",
         "default": True, "send_default": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "unifically",
                    "field": "prompt_extend"}},
        {"id": "watermark", "type": "toggle",
         "label": "Model watermark",
         "default": False, "send_default": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "unifically",
                    "field": "watermark"}},
        _seed("unifically", 2147483647)),
        "inputs": {"end_frame": True}},

    # Video wave B, exact wired routes read 2026-12-15.
    # Structured shots, elements, characters, voices and
    # source video systems with incomplete fields or prices
    # are absent. See the internal wave ledger.
    "kling26_motion": {"controls": (), "inputs": {}},
    "kling3_motion": {"controls": (), "inputs": {}},
    "kling3": {"controls": (
        _sound("toapis", "audio", variant=True),
        {"id": "guidance_scale", "type": "number",
         "label": "Prompt strength", "optional": True,
         "min": 0, "max": 1, "default": 0.5,
         "help": "Leave it empty for the model choice.",
         "billing": {"kind": "included"},
         "submit": {"builder": "toapis",
                    "field": ("metadata", "cfg_scale")}},
        {"id": "negative_prompt", "type": "text",
         "label": "Anything to avoid", "optional": True,
         "max_chars": 2500, "legacy": "negative_prompt",
         "gate_text": True, "billing": {"kind": "included"},
         "submit": {"builder": "toapis",
                    "field": ("metadata", "negative_prompt")}},
        {"id": "shot_type", "type": "select",
         "label": "Shots", "optional": True,
         "options": (("single", "One shot"),
                     ("multi", "Several shots")),
         "billing": {"kind": "included"},
         "submit": {"builder": "toapis",
                    "field": "shot_type"}}),
        "inputs": {"end_frame": True}},
    "kling4_flash": {
        "controls": (_sound("unifically", "native_audio"),),
        "inputs": {"references": ("images",)}},
    "kling45_preview": {"controls": (),
                        "inputs": {"end_frame": True}},
    "kling3_omni": {
        "controls": (_sound("unifically", "native_audio",
                            variant=True,
                            resolutions=("720p", "1080p")),),
        "inputs": {"end_frame": True,
                   "references": ("images",)}},
    "kling26_std": {"controls": (),
                    "inputs": {"end_frame": True}},
    "kling26_pro": {
        "controls": (_sound("unifically", "native_audio",
                            variant=True),),
        "inputs": {"end_frame": True}},
    "kling_o1": {"controls": (),
                 "inputs": {"end_frame": True,
                            "references": ("images",)}},
    # Kling O3 Standard and Pro (2026-12-18, WaveSpeed):
    # the endpoints document one control, the sound toggle
    # (their field is "sound", not "generate_audio"); no
    # seed field is published, so none is sold. Sound is
    # priced into the lane's rate row (the with-sound
    # basis), so the toggle bills as included.
    "kling_o3": {"controls": (_sound("wavespeed", field="sound"),),
                 "inputs": {"end_frame": True,
                            "references": ("images",)}},
    "kling_o3_pro": {"controls": (_sound("wavespeed",
                                         field="sound"),),
                     "inputs": {"end_frame": True,
                                "references": ("images",)}},
    "kling21": {"controls": (), "inputs": {"end_frame": True}},
    "kling21_master": {"controls": (), "inputs": {}},
    "kling25_turbo": {"controls": (),
                      "inputs": {"end_frame": True}},
    "kling3_turbo": {"controls": (), "inputs": {}},
    "veo3": {"controls": (),
             "inputs": {"end_frame": True,
                        "references": ("images",)}},
    "veo3_fast": {"controls": (),
                  "inputs": {"end_frame": True,
                             "references": ("images",)}},
    "veo3_lite": {
        "controls": (_seed("unifically", resolutions=("4K",)),
                     _filtered_sound(("4K",))),
        "inputs": {"end_frame": True,
                   "references": ("images",)}},
    "veo3_lite_relaxed": {
        "controls": (_seed("unifically"), _filtered_sound()),
        "inputs": {"end_frame": True,
                   "references": ("images",)}},
    "omni12": {
        "controls": (_seed("unifically", 2147483647),
                     _filtered_sound()),
        "inputs": {"end_frame": True,
                   "references": ("images",)}},
    "omni11": {"controls": (_seed("youart"),),
               "inputs": {"end_frame": True,
                          "references": ("videos",)}},
    # YouArt gap fill (2026-12-18): the models YouArt
    # carries that the catalog lacked, each on its cheapest
    # verified route (the route notes live in pricing.py).
    "seedance25_omni": {
        "controls": (_seed("youart"),),
        "inputs": {"references": ("images", "videos", "audios")}},
    "seedance25_flash_omni": {
        "controls": (_seed("youart"),),
        "inputs": {"references": ("images", "videos", "audios")}},
    "omni10": {"controls": (_seed("youart"),),
               "inputs": {"end_frame": True,
                          "references": ("videos",)}},
    "flux3_video": {"controls": (_sound("fal"),), "inputs": {}},
    # Registry integration lanes (2026-12-22): LTX 2.3 carries
    # the fal sound toggle and takes an end frame beside its
    # start frame; FramePack and Mischief 1 are start-frame
    # lanes whose fal schemas take a seed and nothing else.
    "ltx23": {"controls": (_sound("fal"),),
              "inputs": {"end_frame": True}},
    "framepack": {"controls": (_seed("fal"),), "inputs": {}},
    "mischief1": {"controls": (_seed("fal"),), "inputs": {}},
    # Defect-fix expansion lanes (2026-12-22): LTX 2.3 Fast
    # and FLUX 3 Max carry the fal sound toggle; LongCat
    # takes a seed; Grok Imagine Video, the Hailuo 02 pair
    # and Gemini Omni Flash publish no seed or switch on
    # their wired fal schemas, so they carry no controls.
    # None of the six takes an end frame or references.
    "longcat_video": {"controls": (_seed("fal"),), "inputs": {}},
    "longcat_video_distilled": {"controls": (_seed("fal"),),
                                "inputs": {}},
    "ltx23_fast": {"controls": (_sound("fal"),), "inputs": {}},
    "flux3_max": {"controls": (_sound("fal"),), "inputs": {}},
    "hailuo02": {"controls": (), "inputs": {}},
    "hailuo02_pro": {"controls": (), "inputs": {}},
    # Catalog expansion wave 3 lanes (2026-12-22), from
    # each model's captured fal schema. HeyGen Video takes
    # a seed and its prompt polish select beside reference
    # media of every kind; the Veo 3 fal pair carries the
    # priced sound toggle, a negative prompt and a seed,
    # with an end frame and image references like the
    # shelf's Veo lanes; PixVerse C1's sound rides fal's
    # generate_audio_switch field; Hailuo 02 Fast and
    # FramePack F1 mirror their base lanes; Vidu Q1 takes
    # a seed and its movement select on every endpoint
    # (its style select is not exposed because the
    # start-end endpoint publishes no style field);
    # Kandinsky 6 Pro carries sound, seed and a negative
    # prompt (its steps and upscale fields would change
    # the flat price, so they stay unexposed); LTX Video
    # 13B Distilled takes a seed and a negative prompt.
    "heygen_video": {"controls": (
        _seed("fal"),
        {"id": "prompt_enhancement", "type": "select",
         "label": "Prompt polish", "optional": True,
         "options": (("turbo", "Turbo"), ("quality", "Quality"),
                     ("ultraquality", "Ultra quality"),
                     ("disabled", "Off")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal",
                    "field": "prompt_enhancement"}}),
        "inputs": {"references": ("images", "videos", "audios")}},
    "veo3_fal": {"controls": (
        _sound("fal", variant=True), _negative("fal", 500),
        _seed("fal")),
        "inputs": {"end_frame": True,
                   "references": ("images",)}},
    "veo3_fast_fal": {"controls": (
        _sound("fal", variant=True), _negative("fal", 500),
        _seed("fal")),
        "inputs": {"end_frame": True,
                   "references": ("images",)}},
    "pixverse_c1": {"controls": (
        _sound("fal", field="generate_audio_switch",
               variant=True),
        _seed("fal")),
        "inputs": {"references": ("images",)}},
    "hailuo02_fast": {"controls": (), "inputs": {}},
    "framepack_f1": {"controls": (_seed("fal"),), "inputs": {}},
    "vidu_q1": {"controls": (
        _seed("fal"),
        {"id": "movement_amplitude", "type": "select",
         "label": "Movement", "optional": True,
         "options": (("auto", "Auto"), ("small", "Small"),
                     ("medium", "Medium"), ("large", "Large")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal",
                    "field": "movement_amplitude"}}),
        "inputs": {"end_frame": True,
                   "references": ("images",)}},
    "kandinsky6_pro": {"controls": (
        _sound("fal"), _seed("fal"), _negative("fal", 500)),
        "inputs": {}},
    "ltxv13b_distilled": {"controls": (
        _seed("fal"), _negative("fal", 500)), "inputs": {}},
    "wan3_omni_ref": {
        "controls": (_seed("fal"),),
        "inputs": {"references": ("images", "videos", "audios")}},
    "kling_o3_vref": {
        "controls": (_seed("wavespeed"),),
        "inputs": {"references": ("images", "videos")}},
    "happyhorse_ref": {
        "controls": (_seed("wavespeed"),),
        "inputs": {"references": ("images",)}},
    "happyhorse_edit": {
        "controls": (_seed("wavespeed"),),
        "inputs": {"references": ("images", "videos")}},
    "vidu_20": {"controls": (), "inputs": {"end_frame": True,
                                           "references": ("images",)}},
    "grok": {"controls": (), "inputs": {}},
    "grok15": {"controls": (),
               "inputs": {"references": ("images",)}},
    "grok15_lite": {
        "controls": (_sound("unifically", "audio"),),
        "inputs": {}},
    # Video wave C, exact wired routes read 2026-12-15.
    # Structured keyframes, source video, edit, extend,
    # professional formats and systems with incomplete
    # fields or prices are absent.
    "hailuo23": {"controls": (), "inputs": {}},
    "minimax_h3": {"controls": (), "inputs": {"end_frame": True,
                   "references": ("images", "videos", "audios")}},
    "luma_ray32": {"controls": (
        {"id": "loop", "type": "toggle", "label": "Loop the clip",
         "optional": True, "modes": ("text",),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "loop"}},),
        "inputs": {"end_frame": True}},
    "ltx25": {"controls": (_seed("spicyapi"),),
              "inputs": {"end_frame": True}},
    "ltx25_fast": {"controls": (
        _sound("fal"),
        {"id": "fps", "type": "select", "label": "Frames each second",
         "optional": True,
         "options": tuple((n, f"{n} frames each second")
                          for n in (24, 25, 48, 50)),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "fps"}},
        {"id": "camera_motion", "type": "select",
         "label": "Camera move", "group": "camera", "optional": True,
         "options": (("dolly_in", "Move in"), ("dolly_out", "Move out"),
                     ("dolly_left", "Move left"),
                     ("dolly_right", "Move right"),
                     ("jib_up", "Rise up"), ("jib_down", "Lower down"),
                     ("static", "Stay still"),
                     ("focus_shift", "Shift focus")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "camera_motion"}}),
        "inputs": {}},
    "happyhorse": {"controls": (), "inputs": {}},
    "pika22": {"controls": (), "inputs": {}},
    "vidu_q2": {"controls": (), "inputs": {}},
    "vidu_q3": {"controls": (_seed("novita"),),
                "inputs": {"end_frame": True}},
    "vidu_q4": {"controls": (
        _sound("kie", "audio", resolutions=("480p", "720p", "1080p")),
        {"id": "video_format", "type": "select",
         "label": "Video format", "optional": True,
         "resolutions": ("2K", "4K"),
         "options": (("h264", "H264"), ("h264_pro", "H264 pro"),
                     ("h265", "H265"), ("h265_pro", "H265 pro")),
         "billing": {"kind": "included"},
         "submit": {"builder": "unifically", "field": "video_format"}},
        {"id": "enhance_prompt", "type": "toggle",
         "label": "Let the model improve the prompt",
         "default": True, "send_default": True,
         "resolutions": ("2K", "4K"),
         "billing": {"kind": "included"},
         "submit": {"builder": "unifically",
                    "field": "enhance_prompt"}}),
        "inputs": {"references": ("images", "audios")}},
    "pixverse_v6": {"controls": (
        _sound("vidlab", variant=True),
        _negative("vidlab", 5000), _seed("vidlab")),
        "inputs": {"end_frame": True}},
    "runway_gen45": {"controls": (_seed("runway"),), "inputs": {}},
    "vidlab15": {"controls": (
        {"id": "accent", "type": "text", "label": "Accent",
         "optional": True, "max_chars": 80, "gate_text": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "vidlab", "field": "accent"}},),
        "inputs": {"references": ("images",)}},
    "vidlab2": {"controls": (_sound("vidlab"), _seed("vidlab")),
                "inputs": {"end_frame": True}},
    "vidra3": {"controls": (_sound("vidlab"), _seed("vidlab")),
               "inputs": {"end_frame": True,
                          "references": ("images", "videos", "audios")}},
    "hailuo23_fast": {"controls": (_optimizer(),), "inputs": {}},
    "minimax_h3_max": {"controls": (
        _seed("unifically", 4294967295, ("480p", "720p")),
        _expansion(("480p", "720p"))),
        "inputs": {"end_frame": True,
                   "references": ("images", "videos", "audios")}},
    "vidu_q3_pro": {"controls": (_seed("vidlab"),),
                    "inputs": {"end_frame": True}},
    "vidu_q3_turbo": {"controls": (_seed("vidlab"),),
                      "inputs": {"end_frame": True}},
    "vidu_q3_mix": {"controls": (_seed("vidlab"),),
                    "inputs": {"references": ("images",)}},
    "skyreels_v4_fast": {"controls": (),
                         "inputs": {"end_frame": True}},
    "skyreels_v4_std": {"controls": (),
                        "inputs": {"end_frame": True}},
    "pixverse_v6_max": {"controls": (
        _sound("vidlab", variant=True), _seed("vidlab")),
        "inputs": {}},
    "hailuo20": {"controls": (_optimizer(),),
                 "inputs": {"end_frame": True}},
    "h3_lite": {"controls": (), "inputs": {"end_frame": True,
                "references": ("images", "videos")}},
    "h3_fast": {"controls": (_seed("unifically", 4294967295),),
                "inputs": {"end_frame": True,
                           "references": ("images", "videos", "audios")}},
    "h3_max_turbo": {"controls": (
        _seed("unifically", 4294967295), _expansion()),
        "inputs": {"end_frame": True}},
    "happyhorse10": {"controls": (_seed("unifically", 2147483647),),
                     "inputs": {"references": ("images",)}},
    "magi2": {"controls": (), "inputs": {"end_frame": True,
              "references": ("images", "videos", "audios")}},
    # MAGI-2.5 (2026-12-29): BeatAPI's own docs for
    # magi-2.5-beta publish no seed, no negative prompt
    # and no sound switch (generate_audio is always true
    # and the shared submit sends it), so the lane is
    # strict with no controls; its inputs are references
    # only, with no end frame (the route takes no frames).
    "magi25": {"controls": (),
               "inputs": {"references": ("images", "videos",
                                          "audios")}},
    # Video uncensored wave, exact wired routes read
    # 2026-12-15. Conflicting, unpriced or structured
    # systems are absent. House uncensored lanes stay on
    # the worker path, where no new control is proven.
    "wan22_unc": {"controls": (_expand_toggle(),
                               _seed("spicyapi", 2147483647)),
                  "inputs": {"end_frame": True}},
    "wan3_unc": {"controls": (_sound(("wavespeed", "spicyapi")),
                              _expand_toggle(("wavespeed",
                                              "spicyapi")),
                              _seed(("wavespeed", "spicyapi"),
                                    2147483647)),
                 "inputs": {"end_frame": True}},
    "minimax_h3_unc": {"controls": (_seed("hotapi"),),
                       "inputs": {"end_frame": True,
                                  "references": ("images", "videos")}},
    "seedance25_unc": {"controls": (
        _sound(("wavespeed", "spicyapi")),
        _seed(("wavespeed", "spicyapi"), 2147483647)),
                       "inputs": {"end_frame": True}},
    "vidu_q3_unc": {"controls": (
        _sound("spicyapi"),
        {"id": "movement", "type": "select",
         "label": "Movement", "group": "camera", "optional": True,
         "options": (("auto", "Auto"), ("small", "Small"),
                     ("medium", "Medium"), ("large", "Large")),
         "billing": {"kind": "included"},
         "submit": {"builder": "spicyapi",
                    "field": "movement_amplitude"}}),
        "inputs": {}},
    "wan26_unc": {"controls": (
        _negative("spicyapi", 500),
        {"id": "shot_type", "type": "select", "label": "Shots",
         "optional": True,
         "options": (("single", "One shot"),
                     ("multi", "Several shots")),
         "billing": {"kind": "included"},
         "submit": {"builder": "spicyapi", "field": "shot_type"}},
        _supplied_audio(), _seed("spicyapi", 2147483647)),
        "inputs": {}},
    "wan27_unc": {"controls": (_sound("spicyapi"),
                               _negative("spicyapi", 500),
                               _supplied_audio(), _seed("spicyapi")),
                  "inputs": {}},
    "wan3pro_unc": {"controls": (), "inputs": {"end_frame": True}},
    "wan3prime_unc": {"controls": (_sound("spicyapi"),
                                   _expand_toggle(),
                                   _seed("spicyapi", 2147483647)),
                      "inputs": {"end_frame": True}},
    "wan22_lora_unc": {"controls": (_seed("spicyapi", 2147483647),),
                       "inputs": {}},
    "seedance2_unc": {"controls": (_sound("spicyapi"),
                                   _seed("spicyapi")),
                      "inputs": {"end_frame": True}},
    "seedance2fast_unc": {"controls": (_sound("spicyapi"),
                                       _seed("spicyapi")),
                          "inputs": {"end_frame": True}},
    "seedance2mini_unc": {"controls": (_sound("spicyapi"),
                                       _seed("spicyapi")),
                          "inputs": {"end_frame": True}},
    "seedance15pro_unc": {"controls": (
        _sound("spicyapi", variant=True),
        _camera_fixed("spicyapi"), _seed("spicyapi")),
        "inputs": {"end_frame": True}},
    "ltx23_unc": {"controls": (_preset(), _seed("spicyapi")),
                  "inputs": {}},
    "ltx23_lora_unc": {"controls": (_preset(), _seed("spicyapi")),
                       "inputs": {}},
    "grok_unc": {"controls": (), "inputs": {}},
    "grok15_unc": {"controls": (_sound("unifically", "audio"),),
                   "inputs": {"references": ("images",)}},
}
# Image wave A, exact wired routes read 2026-12-15.
# Count, layers, documents, video inputs, masks, boxes,
# exact pixels and modes with incomplete fields, prices
# or one file delivery are absent. Reference caps name
# only pictures this platform can classify, price and send.
IMAGE_CONTROLS = {
    "nano_banana_21": {"controls": (_format("beatapi", ("png", "jpeg")),),
                       "inputs": {"references": 14}, "prompt_max": 5000},
    "nano_banana_3": {"controls": (), "inputs": {}},
    "nano_banana_pro": {"controls": (), "inputs": {"references": 14},
                        "prompt_max": 20000},
    "nano_banana_2": {"controls": (), "inputs": {}},
    "gpt_image_26": {"controls": _gpt_image_26_controls(),
                     "inputs": {}},
    "gpt_image_26_sunburst": {"controls": _gpt_image_26_controls(),
                              "inputs": {}},
    "flux_lora": {"controls": (_seed("fal"),), "inputs": {}},
    "soul_id": {"controls": (_seed("wavespeed"),), "inputs": {}},
    "soul2": {"controls": (
        {"id": "seed", "type": "int", "label": "Seed",
         "help": "Enter any number to lock the result. "
                 "The same number with the same prompt and "
                 "settings gives the same result again. "
                 "Leave it blank and every run is random.",
         "optional": True, "min": 1, "max": 1000000, "legacy": "seed",
         "billing": {"kind": "included"},
         "submit": {"builder": "higgsfield", "field": "seed"}},
        # Character strength (2026-12-22): Higgsfield's
        # documented custom_reference_strength, 0 to 1 with
        # a default of 1. It only rides a job whose picked
        # character carries a finished Soul 2.0 training;
        # the submit stamps it beside the reference id and
        # never sends it alone. The floor is 0.05 because
        # Higgsfield's runtime refuses a strength of 0
        # beside a reference (its Soul V2 notes, read
        # 2026-12-22).
        {"id": "custom_reference_strength", "type": "number",
         "label": "Character strength",
         "help": "How strongly the trained character shapes "
                 "the picture. Works when a character trained "
                 "for Soul 2.0 is picked.",
         "optional": True, "min": 0.05, "max": 1, "step": 0.05,
         "default": 1.0,
         "billing": {"kind": "included"},
         "submit": {"builder": "higgsfield",
                    "field": "custom_reference_strength"}},
        _enhance("higgsfield")), "inputs": {}},
    "nano_banana": {"controls": (), "inputs": {}},
    "nano_banana2_lite": {"controls": (), "inputs": {}},
    "seedream55": {"controls": (), "inputs": {"references": 10},
                   "prompt_max": 5000},
    # MiniMax H3 Image pair on WaveSpeed (2026-12-18): the
    # text lane takes no pictures; the edit lane takes up
    # to 9 reference images (WaveSpeed's own H3 image
    # announcement, read 2026-12-18).
    "minimax_h3_image": {"controls": (), "inputs": {}},
    "minimax_h3_edit": {"controls": (),
                        "inputs": {"references": 9}},
    "seedream5pro": {"controls": (), "inputs": {"references": 8},
                     "prompt_max": 20000},
    "seedream50_lite": {"controls": (), "inputs": {}},
    "seedream50_flash": {
        "controls": (_format("unifically", ("jpeg", "jpg", "png")),),
        "inputs": {"references": 10}},
    "seedream45": {"controls": (_format("unifically", ("jpeg", "jpg")),),
                   "inputs": {"references": 14}, "prompt_max": 6000},
    "seedream40": {"controls": (_format("unifically", ("jpeg", "jpg")),),
                   "inputs": {"references": 14}, "prompt_max": 6000},
    # GPT Image 2 rides the ToAPIs generations route,
    # which takes a prompt only: its submit branch sends
    # no pictures and the image submit refuses reference
    # pictures for the route rather than drop them. The
    # entry used to declare 16 references anyway, so the
    # composer offered pictures the create accepted and
    # the submit then refused (2026-12-22). Reference
    # support for the GPT Image family rides the VidLab
    # 2.5 lanes, which declare theirs below.
    "gpt_image2": {"controls": (), "inputs": {},
                   "prompt_max": 20000},
    # Catalog expansion wave 2 (2026-12-22): controls from
    # each model's captured schema (fal's captured endpoint
    # schemas). A control is wired only where the captured
    # schema carries the field.
    "ideogram_v3": {"controls": (
        _seed("fal"), _negative("fal", 500),
        _prompt_toggle("fal", "enable_prompt_expansion")),
        "inputs": {}},
    "ideogram_v2": {"controls": (
        _seed("fal"), _negative("fal", 500),
        _prompt_toggle("fal", "enable_prompt_expansion")),
        "inputs": {}},
    "ideogram_v2a": {"controls": (
        _seed("fal"),
        _prompt_toggle("fal", "enable_prompt_expansion")),
        "inputs": {}},
    "recraft_v3": {"controls": (), "inputs": {}},
    "recraft_v41": {"controls": (), "inputs": {}},
    "minimax_image01": {"controls": (
        _prompt_toggle("fal", "prompt_optimizer"),), "inputs": {}},
    "fibo2": {"controls": (_seed("fal"),), "inputs": {}},
    "qwen_image1": {"controls": (
        _seed("fal"), _negative("fal", 500)), "inputs": {}},
    "qwen_image_2512": {"controls": (
        _seed("fal"), _negative("fal", 500)), "inputs": {}},
    "hidream_i1_full": {"controls": (
        _seed("fal"), _negative("fal", 500)), "inputs": {}},
    "hidream_i1_fast": {"controls": (
        _seed("fal"), _negative("fal", 500)), "inputs": {}},
    "hidream_o1": {"controls": (_seed("fal"),), "inputs": {}},
    "ernie_image": {"controls": (
        _seed("fal"), _negative("fal", 500),
        _prompt_toggle("fal", "enable_prompt_expansion")),
        "inputs": {}},
    "ernie_image_turbo": {"controls": (
        _seed("fal"), _negative("fal", 500),
        _prompt_toggle("fal", "enable_prompt_expansion")),
        "inputs": {}},
    "sd35_large": {"controls": (
        _seed("fal"), _negative("fal", 500)), "inputs": {}},
    "zimage_base": {"controls": (
        _seed("fal"), _negative("fal", 500)), "inputs": {}},
    "gpt_image25_flare": {"controls": (), "inputs": {"references": 16},
                          "prompt_max": 20000},
    "gpt_image25_sunburst": {"controls": (), "inputs": {"references": 16},
                             "prompt_max": 20000},
    "flux2_pro": {"controls": (_seed("vidlab"),),
                  "inputs": {"references": 8}, "prompt_max": 20000},
    "flux2_flex": {"controls": (_seed("vidlab"),),
                   "inputs": {"references": 8}, "prompt_max": 20000},
    "flux2_max": {"controls": (_seed("vidlab"),),
                  "inputs": {"references": 8}, "prompt_max": 20000},
    "flux3_image": {"controls": (), "inputs": {}},
    "flux31_image": {"controls": (
        _format("fal", ("jpeg", "png")),
        _enhance("fal", "enable_prompt_expansion")), "inputs": {}},
    "flux31_image_fast": {"controls": (
        _format("fal", ("jpeg", "png")),
        _enhance("fal", "enable_prompt_expansion")), "inputs": {}},
    "flux3_klein": {"controls": (_steps("unifically"),
                                 _seed("unifically")),
                    "inputs": {"references": 4}},
    "flux_kontext_pro": {"controls": (_seed("vidlab"),), "inputs": {},
                         "prompt_max": 20000},
    "flux3_klein_base": {"controls": (
        _negative("unifically", 1000), _steps("unifically"),
        {"id": "guidance", "type": "number", "label": "Prompt strength",
         "help": "Leave it empty for the model choice.",
         "optional": True, "min": 1, "max": 20,
         "billing": {"kind": "included"},
         "submit": {"builder": "unifically", "field": "guidance"}},
        _seed("unifically")), "inputs": {"references": 4}},
    "flux2_klein9b": {"controls": (_seed("unifically"),), "inputs": {}},
    "flux2_klein4b": {"controls": (_seed("cloudflare"),), "inputs": {}},
    "flux1_schnell": {"controls": (), "inputs": {}},
    "stock": {"controls": (
        {"id": "orientation", "type": "select", "label": "Shape",
         "optional": True,
         "options": (("landscape", "Wide"), ("portrait", "Tall"),
                     ("square", "Square")),
         "billing": {"kind": "included"},
         "submit": {"builder": "stock", "field": "orientation"}},
        {"id": "minimum_size", "type": "select",
         "label": "Smallest photo size", "optional": True,
         "options": (("large", "Large"), ("medium", "Medium"),
                     ("small", "Small")),
         "billing": {"kind": "included"},
         "submit": {"builder": "stock", "field": "size"}}),
        "inputs": {}},
    "sdxl_ovh": {"controls": (_negative("ovhcloud", 1000),), "inputs": {}},
    "ugc_image1": {"controls": (
        {"id": "mode", "type": "select", "label": "Picture mode",
         "optional": True, "options": (("edit", "Edit your pictures"),),
         "billing": {"kind": "included"},
         "submit": {"builder": "vidlab", "field": ("extra", "mode")}},),
        "inputs": {"references": 15}, "prompt_max": 2000},
    "house": {"controls": (_seed("house", 999999999),), "inputs": {}},
    # Image wave B, exact wired routes read 2026-12-15.
    # Count above one, layers, masks, structured picture
    # roles beyond the named long page picks, token priced
    # expansions and fields or prices the route does not
    # publish are absent, never guessed.
    "seedream55_unc": {"controls": (), "inputs": {}},
    "seedream5pro_unc": {"controls": (
        {"id": "thinking", "type": "toggle",
         "label": "Let the model think first",
         "default": True, "send_default": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "spicyapi",
                    "field": "enable_thinking"}},
        _format("spicyapi", ("jpeg", "png"))),
        "inputs": {}, "prompt_max": 5000},
    "zimage_unc": {"controls": (
        _pixels("width", "Exact width in pixels", 1536),
        _pixels("height", "Exact height in pixels", 1536),
        _prompt_toggle("spicyapi", "enable_prompt_expansion",
                       variant=True),
        _seed("spicyapi", 2147483647)),
        "inputs": {}, "prompt_max": 100000},
    "zimage_pro_unc": {"controls": (
        _pixels("width", "Exact width in pixels", 2560),
        _pixels("height", "Exact height in pixels", 2560),
        _prompt_toggle("spicyapi", "enable_prompt_expansion"),
        _seed("spicyapi", 2147483647)),
        "inputs": {}, "prompt_max": 100000},
    "krea2_verite": {"controls": (_seed("house", 999999999),),
                     "inputs": {}},
    "longcat": {"controls": (_seed("house", 999999999),), "inputs": {}},
    "qwen_edit_unc": {"controls": (_seed("spicyapi"),), "inputs": {}},
    "midjourney_v7": {"controls": (_seed("vidlab"),),
                      "inputs": {"references": 4}, "prompt_max": 20000},
    "midjourney_v82": {"controls": (), "inputs": {}},
    "midjourney_v81": {"controls": (), "inputs": {}},
    "midjourney_v61": {"controls": (), "inputs": {}},
    "midjourney_niji7": {"controls": (), "inputs": {}},
    "midjourney_niji8": {"controls": (), "inputs": {}},
    "qwen_image20": {"controls": (), "inputs": {"references": 3},
                     "prompt_max": 800},
    "qwen_image20_pro": {"controls": (
        _negative("unifically", 500),
        _prompt_toggle("unifically", "prompt_extend", default=True),
        _seed("unifically")), "inputs": {}, "prompt_max": 800},
    "qwen_image30": {"controls": (), "inputs": {}, "prompt_max": 20000},
    "qwen_image30_pro": {"controls": (), "inputs": {},
                         "prompt_max": 20000},
    # Qwen Image 3.5 on fal (2026-12-30): fal's schema for
    # both endpoints takes a seed, an output format (jpeg,
    # png, webp), prompt expansion and a background switch
    # (auto / transparent, the model's native RGBA output);
    # it publishes no negative prompt field, so none is
    # sold. Up to 10 reference pictures ride the edit
    # endpoint. The prompt cap is fal's documented 5,000
    # characters.
    "qwen_image35": {"controls": (
        _seed("fal"),
        _format("fal", ("jpeg", "png", "webp")),
        _enhance("fal", "enable_prompt_expansion"),
        {"id": "background", "type": "select",
         "label": "Background", "optional": True,
         "help": "Leave it empty for the model choice.",
         "options": (("auto", "Automatic"),
                     ("transparent", "Transparent")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "background"}}),
        "inputs": {"references": 10}, "prompt_max": 5000},
    "wan27_image": {"controls": (_seed("vidlab"),),
                    "inputs": {"references": 9}, "prompt_max": 5000},
    "wan27_image_pro": {"controls": (_seed("vidlab"),),
                        "inputs": {"references": 9}, "prompt_max": 5000},
    # MAI Image 2.6 pair on VidLab (flipped back
    # 2026-12-18): VidLab's model pages document no output
    # format field (prompt, resolution, aspect ratio and n
    # only, and VidLab refuses a field the model does not
    # take), so the SpicyAPI format control is gone; the
    # prompt cap is VidLab's documented 20,000 characters.
    "mai_image26": {"controls": (), "inputs": {},
                    "prompt_max": 20000},
    "mai_image26_flash": {"controls": (), "inputs": {},
                          "prompt_max": 20000},
    "mai_image27": {"controls": (), "inputs": {}},
    "mai_image27_flash": {"controls": (), "inputs": {}},
    "hunyuan_image35": {"controls": (_seed("vidlab"),),
                        "inputs": {"references": 4}, "prompt_max": 20000},
    "grok_imagine_image": {"controls": (
        _prompt_toggle("unifically", "upsample_prompt", default=True,
                       label="Let the model improve the prompt"),),
        "inputs": {}},
    "grok_imagine_image20": {"controls": (),
                             "inputs": {"references": 3},
                             "prompt_max": 20000},
    "grok_imagine_image20_quality": {"controls": (), "inputs": {}},
    "grok_imagine15_edit": {"controls": (),
                            "inputs": {"references": 4},
                            "prompt_max": 20000},
    "grok_imagine_unc": {"controls": (
        _prompt_toggle("unifically", "upsample_prompt", default=True,
                       label="Let the model improve the prompt"),),
        "inputs": {}},
    "grok_imagine20_unc": {"controls": (
        _prompt_toggle("unifically", "upsample_prompt", default=True,
                       label="Let the model improve the prompt"),),
        "inputs": {}},
    "kling21_image": {"controls": (
        {"id": "mode", "type": "select", "label": "Picture mode",
         "default": "character", "send_default": True,
         "options": (("character", "Keep the character"),
                     ("restyle", "Restyle one picture"),
                     ("portrait", "Portrait from one picture")),
         "billing": {"kind": "included"},
         "submit": {"builder": "unifically",
                    "field": "reference_mode"}},
        {"id": "fidelity", "type": "number",
         "label": "How closely to follow the picture",
         "help": "Leave it empty for the model choice.",
         "optional": True, "min": 0, "max": 1,
         "billing": {"kind": "included"},
         "submit": {"builder": "unifically", "field": "fidelity"}},
        {"id": "human_fidelity", "type": "number",
         "label": "How closely to keep the face",
         "help": "Portrait mode only. Leave it empty for the model choice.",
         "optional": True, "min": 0, "max": 1,
         "billing": {"kind": "included"},
         "submit": {"builder": "unifically",
                    "field": "human_fidelity"}}),
        "inputs": {"references": 4}},
    "kling3_image": {"controls": (), "inputs": {"references": 10}},
    "kling3_omni_image": {"controls": (), "inputs": {"references": 10}},
    "kling4_image": {"controls": (
        {"id": "picture_use", "type": "select",
         "label": "What your pictures are for", "optional": True,
         "sizes": ("web_1K", "web_2K"),
         "help": "One sets style or subject. Two set style, then subject.",
         "options": (("style", "Style picture"),
                     ("subject", "Subject picture"),
                     ("both", "Style then subject")),
         "billing": {"kind": "included"}},),
        "inputs": {"references": 10}},
    "kling_o1_image": {"controls": (), "inputs": {"references": 10}},
    "wan26_image": {"controls": (
        _negative("unifically", 500),
        _prompt_toggle("unifically", "prompt_extend", default=True),
        _seed("unifically")),
        "inputs": {"references": 4}, "prompt_max": 2000},
    "zimage_turbo": {"controls": (
        _prompt_toggle("unifically", "prompt_extend", variant=True),
        _seed("unifically")), "inputs": {}, "prompt_max": 800},
}

# Audio lanes (2026-12-18): the five models Jack named from
# his YouArt screenshot, each selling only the settings its
# verified route really takes. Speech sells a voice, a
# language and delivery settings. The Seed Audio scene lanes
# sell output shape and delivery settings. The music lanes
# sell what their routes take, lyrics and style words riding
# the create body and the settings below.
_ELEVENLABS_VOICES = (
    ("Rachel", "Rachel"), ("Aria", "Aria"), ("Roger", "Roger"),
    ("Sarah", "Sarah"), ("Laura", "Laura"),
    ("Charlie", "Charlie"), ("George", "George"),
    ("Callum", "Callum"), ("River", "River"), ("Liam", "Liam"),
    ("Charlotte", "Charlotte"), ("Alice", "Alice"),
    ("Matilda", "Matilda"), ("Will", "Will"),
    ("Jessica", "Jessica"), ("Eric", "Eric"),
    ("Chris", "Chris"), ("Brian", "Brian"),
    ("Daniel", "Daniel"), ("Lily", "Lily"), ("Bill", "Bill"),
)
_AUDIO_LANGUAGES = (
    ("en", "English"), ("es", "Spanish"), ("fr", "French"),
    ("de", "German"), ("it", "Italian"), ("pt", "Portuguese"),
    ("zh", "Chinese"), ("ja", "Japanese"), ("ko", "Korean"),
    ("hi", "Hindi"), ("ar", "Arabic"), ("ru", "Russian"),
    ("nl", "Dutch"), ("pl", "Polish"), ("sv", "Swedish"),
    ("tr", "Turkish"), ("id", "Indonesian"),
    ("uk", "Ukrainian"), ("cs", "Czech"), ("el", "Greek"),
    ("fi", "Finnish"), ("da", "Danish"),
    ("no", "Norwegian"), ("ro", "Romanian"),
)
_SEED_SAMPLE_RATES = (
    (8000, "8000 Hz"), (16000, "16000 Hz"), (24000, "24000 Hz"),
    (32000, "32000 Hz"), (44100, "44100 Hz"), (48000, "48000 Hz"),
)

# The thirty target languages in the Seed Audio video
# translation schema on fal, read 2026-12-19. The value is
# the exact code the endpoint takes.
_SEED_TRANSLATION_LANGUAGES = (
    ("zh", "Chinese"), ("en", "English"), ("ja", "Japanese"),
    ("ko", "Korean"), ("de", "German"), ("fr", "French"),
    ("pt-BR", "Portuguese Brazil"), ("th", "Thai"),
    ("id", "Indonesian"), ("vi", "Vietnamese"),
    ("ms", "Malay"), ("fil", "Filipino"), ("it", "Italian"),
    ("ru", "Russian"), ("nl", "Dutch"), ("pl", "Polish"),
    ("tr", "Turkish"), ("sv", "Swedish"),
    ("es-ES", "Spanish Spain"), ("es-MX", "Spanish Mexico"),
    ("ar", "Arabic"), ("pt-PT", "Portuguese Portugal"),
    ("fi", "Finnish"), ("da", "Danish"), ("no", "Norwegian"),
    ("cs", "Czech"), ("hu", "Hungarian"), ("el", "Greek"),
    ("ro", "Romanian"), ("hi", "Hindi"),
)


def _seed_audio_controls():
    return (
        {"id": "output_format", "type": "select",
         "label": "File type", "optional": True,
         "options": (("mp3", "MP3"), ("wav", "WAV"),
                     ("ogg_opus", "Ogg Opus"), ("pcm", "PCM")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "output_format"}},
        {"id": "sample_rate", "type": "select",
         "label": "Sample rate", "optional": True,
         "options": _SEED_SAMPLE_RATES,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "sample_rate"}},
        {"id": "speed", "type": "number", "label": "Speed",
         "help": "One is normal speed.",
         "optional": True, "min": 0.5, "max": 2, "step": 0.05,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "speed"}},
        {"id": "volume", "type": "number", "label": "Volume",
         "help": "One is normal volume.",
         "optional": True, "min": 0.5, "max": 2, "step": 0.05,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "volume"}},
        {"id": "pitch", "type": "int", "label": "Pitch shift",
         "help": "Semitones up or down. Zero is the natural pitch.",
         "optional": True, "min": -12, "max": 12,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "pitch"}},
    )


def _suno_model_control():
    # The V6 family as Kie documents it (docs.kie.ai, read
    # 2026-12-19): V6, V6 Mini, V6 Wild, V6.1 and V6.1 Wild.
    # The V4 and V5 lines are deprecated there and stay out.
    # A MIDI reference rides only V6.1, V6.1 Wild and V6
    # Wild; the create path refuses any other pairing rather
    # than letting Kie swap the model on its own.
    return {"id": "suno_model", "type": "select", "label": "Model",
            "default": "V6", "send_default": True,
            "options": (("V6", "V6"), ("V6_MINI", "V6 Mini"),
                        ("V6_WILD", "V6 Wild"), ("V6_1", "V6.1"),
                        ("V6_1_WILD", "V6.1 Wild")),
            "billing": {"kind": "included"},
            "submit": {"builder": "kie", "field": "model"}}


def _suno_instrumental_control():
    return {"id": "instrumental", "type": "toggle",
            "label": "Instrumental only",
            "help": "Music with no singing.",
            "default": False, "send_default": True,
            "billing": {"kind": "included"},
            "submit": {"builder": "kie", "field": "instrumental"}}


def _suno_style_control(required=False):
    return {"id": "style", "type": "text", "label": "Style",
            "help": "The sound you want, in a few words.",
            "optional": not required, "max_chars": 1000,
            "gate_text": True,
            "billing": {"kind": "included"},
            "submit": {"builder": "kie", "field": "style"}}


def _suno_title_control(required=False, max_chars=100):
    return {"id": "title", "type": "text", "label": "Song title",
            "optional": not required, "max_chars": max_chars,
            "gate_text": True,
            "billing": {"kind": "included"},
            "submit": {"builder": "kie", "field": "title"}}


def _suno_negative_control(required=False, max_chars=200):
    return {"id": "negative_tags", "type": "text",
            "label": "Leave out",
            "help": "Sounds the song should avoid.",
            "optional": not required, "max_chars": max_chars,
            "gate_text": True,
            "billing": {"kind": "included"},
            "submit": {"builder": "kie", "field": "negative_tags"}}


# The stem names Kie documents for one stem separation
# (docs.kie.ai, read 2026-12-19). The value is the exact
# string the endpoint takes; the label drops the one hyphen
# the copy rule bars.
_SUNO_STEM_NAMES = tuple(
    (name, name.replace("-", " ")) for name in (
        "Lead Vocal", "Drum Kit", "Kick", "Snare", "Risers",
        "Bass", "Backing Vocals", "Piano", "Electric Guitar",
        "Percussion", "String Section", "Synth",
        "Acoustic Guitar", "Sound Effects", "Synth Pad",
        "Synth Bass", "Guitar", "Brass Section", "Organ",
        "Electronic Drum Kit", "Lead Electric Guitar",
        "Synth Keys", "Rhythm Electric Guitar", "Electric Piano",
        "Upright Bass", "Keyboards", "Distorted Electric Guitar",
        "Synth Strings", "Synth Lead", "Woodwinds",
        "Rhythm Acoustic Guitar", "Flute", "Harp", "Tambourine",
        "Trumpet", "Arpeggiator", "Accordion", "Fiddle",
        "Pedal Steel Guitar", "Synth Voice", "Violin",
        "Digital Piano", "Synth Brass", "Mandolin", "Choir",
        "Banjo", "Bells", "Clarinet", "Tenor Saxophone",
        "Trombone", "Shaker", "French Horn", "Glockenspiel",
        "Electric Bass", "Cello", "Timpani", "Harmonica",
        "Marimba", "Vibraphone", "Lap Steel Guitar",
        "Saxophone", "Orchestra", "Horns", "Cymbals",
        "Hand Clap", "Oboe", "Celesta", "Congas", "Drone",
        "Alto Saxophone", "Double Bass", "Ukulele",
        "Harpsichord", "Baritone Saxophone", "Xylophone",
        "Tuba", "Bass Guitar", "Whistle", "Lead Guitar",
        "Rhodes", "808", "Bongos", "Bassoon", "Cowbell",
        "Viola", "Sitar", "Steel Drums", "Piccolo", "Theremin",
        "Bagpipes", "Hi-Hat", "Music Box", "Melodica", "Tabla",
        "Koto", "Djembe", "Taiko", "Didgeridoo"))


# The 43 preset voices on Mistral's own voices page (read
# 2026-12-22). The value is the exact voice_id the speech
# endpoint takes and the label names the voice, its
# language and its gender in plain words.
_VOXTRAL_VOICES = (
    ("voice_478", "Sheila English US Female"), ("voice_447", "Margaret English US Female"),
    ("voice_485", "Rob English US Male"), ("voice_3150", "James English US Male"),
    ("voice_1787", "Mary English UK Female"), ("voice_1786", "Sky English UK Female"),
    ("voice_1788", "David English UK Male"), ("voice_590", "Harriet English UK Female"),
    ("voice_591", "Fred English UK Male"), ("voice_3149", "Hugo English UK Male"),
    ("voice_3147", "Howard English UK Male"), ("voice_592", "Marie French Female"),
    ("voice_3137", "Manon French Female"), ("voice_589", "Lea French Female"),
    ("voice_3141", "Camille French Female"), ("voice_3159", "Julien French Male"),
    ("voice_3161", "Baptiste French Male"), ("voice_483", "Elena Spanish Female"),
    ("voice_481", "Heidi German Female"), ("voice_3158", "Jonas German Male"),
    ("voice_482", "Lorenzo Italian Male"), ("voice_480", "Gabriela Portuguese Female"),
    ("voice_479", "Maryam Arabic Female"), ("voice_3143", "Jordi Catalan Male"),
    ("voice_3139", "Ananya Hindi Female"), ("voice_3153", "Himanshu Hindi Male"),
    ("voice_3146", "Olivia Hungarian Female"), ("voice_3133", "Haruto Japanese Male"),
    ("voice_3136", "Sung Korean Male"), ("voice_3135", "Jin Korean Male"),
    ("voice_3145", "Lotte Dutch Female"), ("voice_3160", "Willem Dutch Male"),
    ("voice_3157", "Wouter Dutch Flemish Male"), ("voice_3134", "Lars Norwegian Male"),
    ("voice_3154", "Leon Polish Male"), ("voice_3155", "Irina Romanian Female"),
    ("voice_3132", "Tatiana Russian Female"), ("voice_3156", "Dmitri Russian Male"),
    ("voice_3138", "Oran Turkish Male"), ("voice_3140", "Taras Ukrainian Male"),
    ("voice_3144", "Huong Vietnamese Female"), ("voice_3142", "Mei Chinese Female"),
    ("voice_3162", "Ka Yan Cantonese Female"),
)
# The base language codes Mistral documents for forcing
# the spoken language (its languages page, read
# 2026-12-22). Regional codes are refused by the endpoint
# in this field, and Luxembourgish and Urdu cannot be
# forced, so neither rides here.
_VOXTRAL_LANGUAGES = (
    ("ar", "Arabic"), ("bg", "Bulgarian"),
    ("yue", "Cantonese"), ("ca", "Catalan"),
    ("zh", "Chinese"), ("hr", "Croatian"),
    ("cs", "Czech"), ("da", "Danish"),
    ("nl", "Dutch"), ("en", "English"),
    ("fil", "Filipino"), ("fi", "Finnish"),
    ("fr", "French"), ("de", "German"),
    ("el", "Greek"), ("hi", "Hindi"),
    ("hu", "Hungarian"), ("is", "Icelandic"),
    ("id", "Indonesian"), ("it", "Italian"),
    ("ja", "Japanese"), ("ko", "Korean"),
    ("lv", "Latvian"), ("no", "Norwegian"),
    ("pl", "Polish"), ("pt", "Portuguese"),
    ("ro", "Romanian"), ("ru", "Russian"),
    ("sk", "Slovak"), ("sl", "Slovenian"),
    ("es", "Spanish"), ("sv", "Swedish"),
    ("ta", "Tamil"), ("th", "Thai"),
    ("tr", "Turkish"), ("uk", "Ukrainian"),
    ("vi", "Vietnamese"),
)

AUDIO_CONTROLS = {
    "elevenlabs_v3": {"controls": (
        {"id": "voice", "type": "select", "label": "Voice",
         "optional": True, "options": _ELEVENLABS_VOICES,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "voice"}},
        {"id": "language_code", "type": "select",
         "label": "Language", "optional": True,
         "options": _AUDIO_LANGUAGES,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "language_code"}},
        {"id": "stability", "type": "number", "label": "Stability",
         "help": "Higher holds one tone. Lower moves more.",
         "optional": True, "min": 0, "max": 1, "step": 0.05,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "stability"}},
        {"id": "apply_text_normalization", "type": "select",
         "label": "Reading numbers and dates", "optional": True,
         "options": (("auto", "Let the model decide"),
                     ("on", "Always read them out"),
                     ("off", "Read them as written")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal",
                    "field": "apply_text_normalization"}},
        {"id": "output_format", "type": "select",
         "label": "File type", "optional": True,
         "options": (("mp3_44100_128", "MP3 standard"),
                     ("mp3_44100_192", "MP3 high"),
                     ("mp3_44100_64", "MP3 small"),
                     ("mp3_22050_32", "MP3 smallest")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "output_format"}}),
        "inputs": {}, "prompt_max": 5000},
    # Voxtral Mini TTS 3.1 (2026-12-22): Mistral's speech
    # endpoint fields from its own docs that day. Every
    # request needs a voice, so the voice pick carries a
    # default and always sends. Settings sit in alphabetical
    # label order. Voice cloning from a recording, custom
    # pronunciation and watermarking ride the endpoint too
    # and stay unwired this pass, named as registry gaps.
    "voxtral_mini_tts_31": {"controls": (
        {"id": "expressiveness", "type": "number",
         "label": "Expressiveness",
         "help": "Higher follows your words and tags harder.",
         "optional": True, "min": 1, "max": 4, "step": 0.1,
         "billing": {"kind": "included"},
         "submit": {"builder": "mistral",
                    "field": "expressiveness"}},
        {"id": "response_format", "type": "select",
         "label": "File type", "default": "mp3",
         "send_default": True,
         "options": (("mp3", "MP3"), ("wav", "WAV"),
                     ("flac", "FLAC"), ("opus", "Opus"),
                     ("pcm", "PCM")),
         "billing": {"kind": "included"},
         "submit": {"builder": "mistral",
                    "field": "response_format"}},
        {"id": "language", "type": "select",
         "label": "Language", "optional": True,
         "help": "Leave it open and the words decide.",
         "options": _VOXTRAL_LANGUAGES,
         "billing": {"kind": "included"},
         "submit": {"builder": "mistral", "field": "language"}},
        {"id": "voice", "type": "select", "label": "Voice",
         "default": "voice_478", "send_default": True,
         "options": _VOXTRAL_VOICES,
         "billing": {"kind": "included"},
         "submit": {"builder": "mistral", "field": "voice_id"}}),
        "inputs": {}, "prompt_max": 5000},
    # Seed Audio references (2026-12-19): fal's own schemas
    # for both endpoints take reference audio clips and one
    # reference image, never both kinds at once. The 1.5
    # schema takes up to 6 clips, the 1.0 schema up to 3.
    # Neither schema takes a duration: fal's live OpenAPI
    # document for the 1.5 endpoint (read 2026-12-22) lists
    # prompt, references, output format, sample rate, speed,
    # volume and pitch, and no length field, whatever third
    # party schema mirrors claim. The prompt sets the
    # length and the lane settles on the delivered seconds,
    # so no length control is declared here.
    "seed_audio_15": {"controls": _seed_audio_controls(),
                      "inputs": {"references": ("audios", "images"),
                                 "reference_total": 6,
                                 "max_audios": 6, "max_images": 1,
                                 "exclusive_refs": True},
                      "prompt_max": 5000},
    "seed_audio_10": {"controls": _seed_audio_controls(),
                      "inputs": {"references": ("audios", "images"),
                                 "reference_total": 3,
                                 "max_audios": 3, "max_images": 1,
                                 "exclusive_refs": True},
                      "prompt_max": 2048},
    "open_suno": {"controls": (
        {"id": "custom_mode", "type": "toggle",
         "label": "Custom mode",
         "help": "Write your own style and lyrics.",
         "default": False, "send_default": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "custom_mode"}},
        {"id": "instrumental", "type": "toggle",
         "label": "Instrumental only",
         "help": "Music with no singing.",
         "default": False, "send_default": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "instrumental"}},
        _suno_model_control(),
        {"id": "title", "type": "text", "label": "Song title",
         "optional": True, "max_chars": 80, "gate_text": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "title"}},
        {"id": "style", "type": "text", "label": "Style",
         "help": "The sound you want, in a few words.",
         "optional": True, "max_chars": 1000, "gate_text": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "style"}},
        {"id": "negative_tags", "type": "text",
         "label": "Leave out",
         "help": "Sounds the song should avoid.",
         "optional": True, "max_chars": 1000, "gate_text": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "negative_tags"}},
        {"id": "vocal_gender", "type": "select",
         "label": "Singer", "optional": True,
         "options": (("f", "Female voice"), ("m", "Male voice")),
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "vocal_gender"}},
        {"id": "duration", "type": "int",
         "label": "Target length in seconds",
         "help": "Custom mode only. The model aims for it.",
         "optional": True, "min": 10, "max": 360,
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "duration"}},
        {"id": "style_weight", "type": "number",
         "label": "Style strength",
         "help": "Custom mode only. Higher follows the style harder.",
         "optional": True, "min": 0, "max": 1, "step": 0.05,
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "style_weight"}},
        {"id": "weirdness_constraint", "type": "number",
         "label": "Surprise",
         "help": "Custom mode only. Higher takes more chances.",
         "optional": True, "min": 0, "max": 1, "step": 0.05,
         "billing": {"kind": "included"},
         "submit": {"builder": "kie",
                    "field": "weirdness_constraint"}},
        {"id": "audio_weight", "type": "number",
         "label": "Audio weight",
         "help": "Custom mode only. How hard the sound leans on the words.",
         "optional": True, "min": 0, "max": 1, "step": 0.05,
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "audio_weight"}}),
        # Suno references (2026-12-19): in simple mode the
        # generate endpoint takes up to 5 images, 1 video and
        # audio clips as references, 10 attachments in all
        # (docs.kie.ai). Custom mode takes none, and the
        # create path refuses the mix. A MIDI file rides as
        # one more kind (2026-12-19): at most one, and only
        # on V6.1, V6.1 Wild and V6 Wild, which the create
        # path enforces by refusal, never by a silent swap.
        "inputs": {"references": ("images", "videos", "audios",
                                  "midis"),
                   "reference_total": 10,
                   "max_images": 5, "max_videos": 1,
                   "max_midis": 1},
        "prompt_max": 3000},
    "minimax_music2": {"controls": (
        {"id": "sample_rate", "type": "select",
         "label": "Sample rate", "optional": True,
         "options": (("8000", "8000 Hz"), ("16000", "16000 Hz"),
                     ("22050", "22050 Hz"), ("24000", "24000 Hz"),
                     ("32000", "32000 Hz"), ("44100", "44100 Hz")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal",
                    "field": ("audio_setting", "sample_rate")}},
        {"id": "bitrate", "type": "select", "label": "Bitrate",
         "optional": True,
         "options": (("32000", "32 kbps"), ("64000", "64 kbps"),
                     ("128000", "128 kbps"),
                     ("256000", "256 kbps")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal",
                    "field": ("audio_setting", "bitrate")}},
        {"id": "format", "type": "select", "label": "File type",
         "optional": True,
         "options": (("mp3", "MP3"), ("flac", "FLAC"),
                     ("pcm", "PCM")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal",
                    "field": ("audio_setting", "format")}}),
        # MiniMax Music on fal stays text only: fal's own
        # schema for the v2 endpoint takes a prompt, lyrics
        # and sound settings, no reference media (read
        # 2026-12-19). ElevenLabs v3 speech is likewise text
        # and a voice on its fal route.
        "inputs": {}, "prompt_max": 300},
    # The Kie Suno upload family (2026-12-19): each lane is
    # one documented endpoint on the createTask envelope,
    # taking one attached recording (two for a mashup) that
    # the create path hosts through Kie's file upload before
    # the task is made. Required settings are the endpoint's
    # own required fields, so the validator refuses a create
    # that lacks them.
    "suno_cover": {"controls": (
        _suno_instrumental_control(), _suno_model_control(),
        _suno_style_control(), _suno_title_control(max_chars=80),
        _suno_negative_control(max_chars=1000)),
        "inputs": {"references": ("audios",),
                   "reference_total": 1,
                   "max_audios": 1, "min_audios": 1},
        "prompt_max": 5000},
    "suno_extend_upload": {"controls": (
        _suno_instrumental_control(), _suno_model_control(),
        {"id": "continue_at", "type": "number",
         "label": "Extend from second",
         "help": "Where the new part begins, in seconds.",
         "optional": True, "min": 0,
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "continue_at"}},
        _suno_style_control(), _suno_title_control()),
        "inputs": {"references": ("audios",),
                   "reference_total": 1,
                   "max_audios": 1, "min_audios": 1},
        "prompt_max": 5000},
    "suno_add_vocals": {"controls": (
        _suno_title_control(required=True),
        _suno_style_control(required=True),
        _suno_negative_control(required=True),
        _suno_model_control(),
        {"id": "vocal_gender", "type": "select",
         "label": "Singer", "optional": True,
         "options": (("f", "Female voice"), ("m", "Male voice")),
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "vocal_gender"}}),
        "inputs": {"references": ("audios",),
                   "reference_total": 1,
                   "max_audios": 1, "min_audios": 1},
        "prompt_max": 5000},
    "suno_add_instrumental": {"controls": (
        _suno_title_control(required=True),
        {"id": "tags", "type": "text", "label": "Style tags",
         "help": "The sounds to add, in a few words.",
         "max_chars": 1000, "gate_text": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "tags"}},
        _suno_negative_control(required=True),
        _suno_model_control()),
        "inputs": {"references": ("audios",),
                   "reference_total": 1,
                   "max_audios": 1, "min_audios": 1},
        "prompt_max": 5000},
    "suno_mashup": {"controls": (
        _suno_style_control(required=True),
        _suno_title_control(required=True),
        _suno_model_control()),
        "inputs": {"references": ("audios",),
                   "reference_total": 2,
                   "max_audios": 2, "min_audios": 2},
        "prompt_max": 5000},
    "suno_stems": {"controls": (
        {"id": "type", "type": "select", "label": "Split",
         "default": "separate_vocal", "send_default": True,
         "options": (("separate_vocal", "Vocals plus backing"),
                     ("split_stem_advanced", "One stem only"),
                     ("split_stem", "All stems")),
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "type"}},
        {"id": "stem_name", "type": "select", "label": "Stem",
         "help": "For the one stem split only.",
         "optional": True, "options": _SUNO_STEM_NAMES,
         "billing": {"kind": "included"},
         "submit": {"builder": "kie", "field": "stem_name"}}),
        "inputs": {"references": ("audios",),
                   "reference_total": 1,
                   "max_audios": 1, "min_audios": 1},
        "prompt_max": 5000},
    # Sonilo on fal (2026-12-19): one reference video in,
    # sound effects timed to it out. The prompt is optional
    # guidance on the maker's own schema.
    "sonilo_sfx": {"controls": (
        {"id": "audio_format", "type": "select",
         "label": "File type", "optional": True,
         "options": (("mp3", "MP3"), ("wav", "WAV"),
                     ("aac", "AAC"), ("flac", "FLAC")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "audio_format"}},
        {"id": "keep_speech_vocal", "type": "toggle",
         "label": "Keep voices in the sound",
         "help": "Speech in the video stays in the result.",
         "default": False, "send_default": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal",
                    "field": "keep_speech_vocal"}}),
        "inputs": {"references": ("videos",),
                   "reference_total": 1,
                   "max_videos": 1, "min_videos": 1},
        "prompt_max": 5000},
    # Runway speech to speech (2026-12-19): one recording in,
    # the same words in the picked voice out, billed per
    # second of the recording. The submit builder shapes the
    # voice object Runway takes, so no apply step runs here.
    # The studio reorganization (2026-12-19) widens it to the
    # shape Runway's current reference documents: the media
    # object takes a video as well as a recording, and the
    # background noise switch rides along. One file in all,
    # of either kind.
    "runway_sts": {"controls": (
        {"id": "voice", "type": "select", "label": "New voice",
         "default": "victoria", "send_default": True,
         "options": (("victoria", "Victoria"),
                     ("clara", "Clara"),
                     ("vincent", "Vincent")),
         "billing": {"kind": "included"},
         "submit": {"builder": "runway", "field": "voice"}},
        {"id": "remove_background_noise", "type": "toggle",
         "label": "Take out background noise",
         "help": "The new voice comes through cleaner.",
         "default": False, "send_default": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "runway",
                    "field": "removeBackgroundNoise"}}),
        "inputs": {"references": ("audios", "videos"),
                   "reference_total": 1,
                   "max_audios": 1, "max_videos": 1,
                   "min_total": 1},
        "prompt_max": 5000},
    # Sonilo combined route (2026-12-19): the same input as
    # the sound track lane, and the call returns the finished
    # video plus the same track as its own file. fal caps the
    # input video at three minutes on this route.
    "sonilo_sfx_video": {"controls": (
        {"id": "audio_format", "type": "select",
         "label": "File type", "optional": True,
         "options": (("mp3", "MP3"), ("wav", "WAV"),
                     ("aac", "AAC"), ("flac", "FLAC")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "audio_format"}},
        {"id": "keep_speech_vocal", "type": "toggle",
         "label": "Keep voices in the sound",
         "help": "Speech in the video stays in the result.",
         "default": False, "send_default": True,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal",
                    "field": "keep_speech_vocal"}}),
        "inputs": {"references": ("videos",),
                   "reference_total": 1,
                   "max_videos": 1, "min_videos": 1},
        "prompt_max": 5000},
    # Sonilo soundtrack route (2026-12-19): a video in, the
    # finished video back with a score written to its cuts.
    "sonilo_music_video": {"controls": (),
        "inputs": {"references": ("videos",),
                   "reference_total": 1,
                   "max_videos": 1, "min_videos": 1},
        "prompt_max": 5000},
    # Sonilo text sound effects (2026-12-19): words in, one
    # sound out, its length picked here up to three minutes.
    # fal bills this endpoint per second of the duration it
    # is handed (its own model page, read 2026-12-22), so
    # the pick prices the job: the bill holds at the picked
    # length and settles on the delivered seconds.
    "sonilo_text_sfx": {"controls": (
        {"id": "duration", "type": "number",
         "label": "Length in seconds",
         "help": "How long the sound runs.",
         "optional": True, "min": 0.5, "max": 180,
         "step": 0.5,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "duration"}},
        {"id": "audio_format", "type": "select",
         "label": "File type", "optional": True,
         "options": (("wav", "WAV"), ("mp3", "MP3"),
                     ("aac", "AAC"), ("flac", "FLAC")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "audio_format"}}),
        "inputs": {}, "prompt_max": 5000},
    # Seed Audio video dubbing (2026-12-19): the video and
    # every word spoken in it are required, voice clips are
    # welcome, and what comes back is a timed voice track,
    # never a finished video.
    "seed_dubbing": {"controls": _seed_audio_controls(),
        "inputs": {"references": ("videos", "audios"),
                   "reference_total": 7,
                   "max_videos": 1, "min_videos": 1,
                   "max_audios": 6},
        "prompt_max": 10000},
    # Seed Audio video translation (2026-12-19): a video of
    # Chinese or English speech and one target language are
    # required. A subtitle file in the target language may
    # ride along. The glossaries field the endpoint also
    # takes stays unwired: it needs a term list editor, and
    # the registry records it as a known gap.
    "seed_translation": {"controls": (
        {"id": "target_language", "type": "select",
         "label": "New language",
         "default": "es-ES", "send_default": True,
         "options": _SEED_TRANSLATION_LANGUAGES,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal",
                    "field": "target_language"}},
        {"id": "dialogue_enhancement", "type": "select",
         "label": "Clearer speech", "optional": True,
         "options": (("off", "Off"), ("low", "Low"),
                     ("medium", "Medium"), ("high", "High")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal",
                    "field": "dialogue_enhancement"}},
        {"id": "output_format", "type": "select",
         "label": "File type", "optional": True,
         "options": (("mp3", "MP3"), ("wav", "WAV"),
                     ("ogg_opus", "Ogg Opus"), ("pcm", "PCM")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "output_format"}},
        {"id": "sample_rate", "type": "select",
         "label": "Sample rate", "optional": True,
         "options": _SEED_SAMPLE_RATES,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "sample_rate"}}),
        "inputs": {"references": ("videos", "files"),
                   "reference_total": 2,
                   "max_videos": 1, "min_videos": 1,
                   "max_files": 1},
        "prompt_max": 5000},
    # Seed Audio stem separation (2026-12-19): one recording
    # in, prompt guided tracks out. The tracks are made
    # again by the model, not lifted out of the source, and
    # the registry says so wherever the two splitters meet.
    "seed_stems": {"controls": (
        {"id": "output_format", "type": "select",
         "label": "File type", "optional": True,
         "options": (("mp3", "MP3"), ("wav", "WAV"),
                     ("ogg_opus", "Ogg Opus"), ("pcm", "PCM")),
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "output_format"}},
        {"id": "sample_rate", "type": "select",
         "label": "Sample rate", "optional": True,
         "options": _SEED_SAMPLE_RATES,
         "billing": {"kind": "included"},
         "submit": {"builder": "fal", "field": "sample_rate"}}),
        "inputs": {"references": ("audios",),
                   "reference_total": 1,
                   "max_audios": 1, "min_audios": 1},
        "prompt_max": 10000},
    # The WAV conversion utility runs off its source job, not
    # off composer settings, so it declares no controls.
    "suno_wav": {"controls": (), "inputs": {},
                 "prompt_max": 5000},
}

_TYPES = ("toggle", "select", "int", "number", "text")
_GROUPS = ("main", "sound", "camera", "details")
_CHAIN = ("same", "first", "drop", "refuse_chained", "increment")
_LEGACY = ("seed", "negative_prompt")
_ID = re.compile(r"^[a-z][a-z0-9_]*$")
_RECORD_KEYS = {
    "id", "type", "label", "help", "group", "default", "send_default",
    "send_default", "optional", "options", "min", "max",
    "step", "max_chars", "modes", "resolutions", "sizes",
    "requires", "conflicts", "chain", "billing", "submit",
    "legacy", "gate_text",
}
# Customer copy rule. Labels and help are plain short
# sentences with none of this punctuation.
_BANNED_COPY = (":", ";", "-", "\u2013", "\u2014")


# The 3D shelf (2026-12-22): seven fal lanes, each billed
# at its schema defaults, so no lane carries a settings
# pick in this pass. The entries declare the prompt cap
# and, on the image lanes, the one picture the job starts
# from. The server enforces the picture itself; the entry
# only tells the composer the lane takes one.
# The APIMODELS twelve (2026-12-23) stand in the same
# shape: the endpoint takes exactly one of words or one
# picture per job, its prompt cap is the same 1024, and
# no lane carries a settings pick in this pass either.
def _t3_select(cid, label, options, default, field):
    return {"id": cid, "type": "select", "label": label,
            "options": options, "default": default,
            "send_default": True,
            "billing": {"kind": "included"},
            "submit": {"builder": "fal", "field": field}}


def _t3_toggle(cid, label, default, field, help_text=None):
    record = {"id": cid, "type": "toggle", "label": label,
              "default": default, "send_default": True,
              "billing": {"kind": "included"},
              "submit": {"builder": "fal", "field": field}}
    if help_text:
        record["help"] = help_text
    return record


def _t3_face_int(cid, label, field, low, high, help_text):
    return {"id": cid, "type": "int", "label": label,
            "help": help_text, "optional": True,
            "min": low, "max": high,
            "billing": {"kind": "included"},
            "submit": {"builder": "fal", "field": field}}


def _tripo_shared():
    return (
        _t3_select("texture_quality", "Texture quality",
                   (("standard", "Standard"), ("detailed", "Detailed"),
                    ("extreme", "Extreme")),
                   "standard", "texture_quality"),
        _t3_select("geometry_quality", "Geometry quality",
                   (("standard", "Standard"), ("detailed", "Detailed")),
                   "standard", "geometry_quality"),
        _t3_face_int("face_limit", "Face limit", "face_limit",
                     1, 2000000,
                     "The most faces the mesh can have. "
                     "Leave it blank and the model chooses."),
        _t3_toggle("pbr", "PBR materials", True, "pbr"),
        _t3_toggle("texture", "Textures", True, "texture"),
        _t3_toggle("auto_size", "Real world size", False, "auto_size",
                   "Scales the model to real world size in meters."),
    )


def _hunyuan_shared():
    return (
        _t3_select("generate_type", "Generation type",
                   (("Normal", "Normal"), ("LowPoly", "Low poly"),
                    ("Geometry", "Bare geometry")),
                   "Normal", "generate_type"),
        _t3_face_int("face_count", "Face count", "face_count",
                     40000, 1500000,
                     "How many faces to aim for. "
                     "Leave it blank and the model chooses."),
        _t3_toggle("enable_pbr", "PBR materials", False, "enable_pbr"),
    )


def _rodin_shared(mesh_options, material_default):
    return (
        _t3_select("quality_mesh_option", "Mesh quality",
                   tuple((v, v) for v in mesh_options),
                   "Auto", "quality_mesh_option"),
        _t3_select("material", "Material",
                   (("PBR", "PBR"), ("Shaded", "Shaded"),
                    ("All", "All"), ("None", "None")),
                   material_default, "material"),
        _t3_toggle("hd_texture", "HD textures", False, "hd_texture"),
        _t3_toggle("texture_delight", "Remove baked lighting", False,
                   "texture_delight",
                   "Takes baked in light and highlights out of "
                   "the textures."),
        _t3_toggle("ta_pose", "Character pose", False, "TAPose",
                   "Builds people in a T pose or A pose so they "
                   "are easier to rig."),
        _t3_toggle("enable_creative_mode", "Creative mode", False,
                   "enable_creative_mode",
                   "Gives the model more freedom when the words "
                   "or the picture are rough."),
    )


_RODIN_MESH = ("Auto", "4K Quad", "8K Quad", "18K Quad", "50K Quad",
               "100K Quad", "200K Quad", "2K Triangle", "20K Triangle",
               "50K Triangle", "150K Triangle", "500K Triangle",
               "1M Triangle", "2M Triangle")
_RODIN_FAST_MESH = ("Auto", "1K Quad", "4K Quad", "8K Quad", "18K Quad",
                    "20K Quad", "2K Triangle", "4K Triangle",
                    "8K Triangle", "10K Triangle", "20K Triangle")

# The 3D settings (Jack, 2026-12-28: Settings on the 3D tab
# did nothing). Every fal lane now declares the picks its
# own fal OpenAPI schema carries, read from those schemas
# the same day. The builder forwards them through
# apply_controls, so each pick lands in the payload under
# its schema name. The APIMODELS lanes below still declare
# nothing: their submit builds a fixed payload and takes
# no settings today, so a pick there would be a lie.
THREED_CONTROLS = {
    "tripo_h35_text": {
        "controls": _tripo_shared() + (
            {"id": "negative_prompt", "type": "text",
             "label": "Negative prompt",
             "help": "Words for what to leave out of the model.",
             "optional": True, "max_chars": 255,
             "billing": {"kind": "included"},
             "submit": {"builder": "fal",
                        "field": "negative_prompt"}},
        ),
        "prompt_max": 1024,
        "inputs": {},
    },
    "tripo_h35_image": {
        "controls": _tripo_shared() + (
            _t3_select("texture_alignment", "Texture alignment",
                       (("original_image", "Your picture"),
                        ("geometry", "The model")),
                       "original_image", "texture_alignment"),
            _t3_select("orientation", "Orientation",
                       (("default", "Standard"),
                        ("align_image", "Match the picture")),
                       "default", "orientation"),
            _t3_toggle("upscale", "Upscale the picture first", False,
                       "upscale"),
        ),
        "prompt_max": 1024,
        "inputs": {"references": ["images"], "max_images": 1},
    },
    "hunyuan3d_v3_text": {
        "controls": _hunyuan_shared(),
        "prompt_max": 1024,
        "inputs": {},
    },
    "hunyuan3d_v3_image": {
        "controls": _hunyuan_shared(),
        "prompt_max": 1024,
        "inputs": {"references": ["images"], "max_images": 1},
    },
    "rodin25_text": {
        "controls": _rodin_shared(_RODIN_MESH, "All"),
        "prompt_max": 1024,
        "inputs": {},
    },
    "rodin25_image": {
        "controls": _rodin_shared(_RODIN_MESH, "All") + (
            _t3_toggle("use_original_alpha", "Keep picture transparency",
                       False, "use_original_alpha"),
        ),
        "prompt_max": 1024,
        "inputs": {"references": ["images"], "max_images": 1},
    },
    "rodin25_fast": {
        "controls": _rodin_shared(_RODIN_FAST_MESH, "Shaded") + (
            _t3_toggle("use_original_alpha", "Keep picture transparency",
                       False, "use_original_alpha"),
        ),
        "prompt_max": 1024,
        "inputs": {"references": ["images"], "max_images": 1},
    },
    "apimodels_tripo_h31_text": {
        "controls": (),
        "prompt_max": 1024,
        "inputs": {},
    },
    "apimodels_tripo_h31_image": {
        "controls": (),
        "prompt_max": 1024,
        "inputs": {"references": ["images"], "max_images": 1},
    },
    "apimodels_tripo_h35_text": {
        "controls": (),
        "prompt_max": 1024,
        "inputs": {},
    },
    "apimodels_tripo_h35_image": {
        "controls": (),
        "prompt_max": 1024,
        "inputs": {"references": ["images"], "max_images": 1},
    },
    "apimodels_tripo_p1_text": {
        "controls": (),
        "prompt_max": 1024,
        "inputs": {},
    },
    "apimodels_tripo_p1_image": {
        "controls": (),
        "prompt_max": 1024,
        "inputs": {"references": ["images"], "max_images": 1},
    },
    "apimodels_tripo_p2_text": {
        "controls": (),
        "prompt_max": 1024,
        "inputs": {},
    },
    "apimodels_tripo_p2_image": {
        "controls": (),
        "prompt_max": 1024,
        "inputs": {"references": ["images"], "max_images": 1},
    },
    "apimodels_hunyuan36_text": {
        "controls": (),
        "prompt_max": 1024,
        "inputs": {},
    },
    "apimodels_hunyuan36_image": {
        "controls": (),
        "prompt_max": 1024,
        "inputs": {"references": ["images"], "max_images": 1},
    },
    "apimodels_hunyuan36_flash_text": {
        "controls": (),
        "prompt_max": 1024,
        "inputs": {},
    },
    "apimodels_hunyuan36_flash_image": {
        "controls": (),
        "prompt_max": 1024,
        "inputs": {"references": ["images"], "max_images": 1},
    },
}


class ControlError(ValueError):
    """A settings refusal whose words may reach a customer."""


def _registry(kind, registry):
    if registry is not None:
        return registry
    if kind == "video":
        return VIDEO_CONTROLS
    if kind == "audio":
        return AUDIO_CONTROLS
    if kind == "threed":
        return THREED_CONTROLS
    return IMAGE_CONTROLS


def _records(kind, lane, registry=None):
    entry = _registry(kind, registry).get(lane) or {}
    return tuple(entry.get("controls") or ())


def _plain_copy(text, where):
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"{where} needs customer copy")
    if any(mark in text for mark in _BANNED_COPY):
        raise ValueError(f"{where} copy carries banned punctuation")


def _check_condition(cond, where):
    if not isinstance(cond, dict):
        raise ValueError(f"{where} condition must be a record")
    subjects = [key for key in ("fact", "control") if key in cond]
    operators = [key for key in ("is", "in", "min", "max")
                 if key in cond]
    if len(subjects) != 1 or len(operators) != 1 \
            or set(cond) != set(subjects + operators):
        raise ValueError(f"{where} condition shape is not supported")


def _check_record(record, where):
    if not isinstance(record, dict):
        raise ValueError(f"{where} setting must be a record")
    unknown = set(record) - _RECORD_KEYS
    if unknown:
        raise ValueError(f"{where} setting has unknown keys {sorted(unknown)}")
    cid = record.get("id")
    if not isinstance(cid, str) or not _ID.match(cid):
        raise ValueError(f"{where} setting id is not a plain id")
    where = f"{where} {cid}"
    if record.get("type") not in _TYPES:
        raise ValueError(f"{where} type is not supported")
    if record.get("group", "details") not in _GROUPS:
        raise ValueError(f"{where} group is not supported")
    if record.get("chain", "same") not in _CHAIN:
        raise ValueError(f"{where} chain rule is not supported")
    if record.get("chain") == "increment" and record["type"] != "int":
        raise ValueError(f"{where} may only increment a whole number")
    _plain_copy(record.get("label"), where)
    if record.get("help") is not None:
        _plain_copy(record["help"], where)
    # Rates live in pricing, never here. A variant record
    # only says the pick changes the base rate. Priced add
    # ons stay unsupported until a lane needs one.
    if record.get("billing", {"kind": "included"}) not in (
            {"kind": "included"}, {"kind": "variant"}):
        raise ValueError(f"{where} billing is not supported yet")
    if record.get("legacy") is not None \
            and record["legacy"] not in _LEGACY:
        raise ValueError(f"{where} legacy field is not supported")
    if record.get("gate_text") and record["type"] != "text":
        raise ValueError(f"{where} text gate needs a text setting")
    for key in ("modes", "resolutions", "sizes"):
        if key in record and (not isinstance(record[key], tuple)
                              or not record[key]
                              or not all(isinstance(v, str)
                                         for v in record[key])):
            raise ValueError(f"{where} {key} must be a tuple of words")
    for key in ("requires", "conflicts"):
        for cond in record.get(key) or ():
            _check_condition(cond, where)
    if record["type"] == "select":
        options = record.get("options") or ()
        if not options:
            raise ValueError(f"{where} needs options")
        seen = []
        for option in options:
            if not isinstance(option, tuple) or len(option) != 2:
                raise ValueError(f"{where} option must be a value and a label")
            value, label = option
            if not isinstance(value, (str, bool, int, float)) \
                    or (isinstance(value, float)
                        and not math.isfinite(value)):
                raise ValueError(f"{where} option value is not supported")
            if seen and type(value) is not type(seen[0]):
                raise ValueError(f"{where} options mix value types")
            if value in seen:
                raise ValueError(f"{where} option repeats")
            seen.append(value)
            _plain_copy(label, where)
    elif record.get("options"):
        raise ValueError(f"{where} options need a select setting")
    if record["type"] in ("int", "number"):
        for key in ("min", "max", "step"):
            value = record.get(key)
            if value is not None and (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)):
                raise ValueError(f"{where} {key} is not a number")
        if record.get("min") is not None \
                and record.get("max") is not None \
                and record["min"] > record["max"]:
            raise ValueError(f"{where} bounds cross")
        if record.get("step") is not None and record["step"] <= 0:
            raise ValueError(f"{where} step must be positive")
    if record["type"] == "text":
        cap = record.get("max_chars")
        if not isinstance(cap, int) or isinstance(cap, bool) or cap <= 0:
            raise ValueError(f"{where} needs a text length cap")
    submit = record.get("submit")
    if submit is not None:
        if not isinstance(submit, dict) \
                or set(submit) - {"builder", "field", "value_map"} \
                or not submit.get("builder") \
                or not submit.get("field"):
            raise ValueError(f"{where} submit record is not supported")
        builder = submit["builder"]
        if not (isinstance(builder, str)
                or (isinstance(builder, tuple) and builder
                    and all(isinstance(part, str) and part
                            for part in builder))):
            raise ValueError(f"{where} submit builder is not supported")
        field = submit["field"]
        if not (isinstance(field, str)
                or (isinstance(field, tuple) and field
                    and all(isinstance(part, str) and part
                            for part in field))):
            raise ValueError(f"{where} submit field is not supported")
    if "default" in record:
        _coerce(record, record["default"])


def validate_schema(video=None, image=None, audio=None):
    """Fail on a schema a later wave could serve by mistake."""
    for kind, registry in (("video", _registry("video", video)),
                           ("image", _registry("image", image)),
                           ("audio", _registry("audio", audio))):
        if not isinstance(registry, dict):
            raise ValueError(f"{kind} settings must be a record")
        for lane, entry in registry.items():
            if not isinstance(entry, dict) \
                    or set(entry) - {"controls", "inputs", "prompt_max"}:
                raise ValueError(f"{kind} {lane} entry is not supported")
            prompt_max = entry.get("prompt_max")
            if prompt_max is not None and (
                    kind not in ("image", "audio")
                    or not isinstance(prompt_max, int)
                    or isinstance(prompt_max, bool) or prompt_max <= 0):
                raise ValueError(f"{kind} {lane} prompt cap is bad")
            inputs = entry.get("inputs")
            if inputs is not None:
                # Audio lanes carried no inputs at all until
                # the 2026-12-19 reference wave proved three
                # of the five original lanes take reference
                # media on their wired routes; audio inputs
                # now declare references with per kind caps,
                # per kind minimums and a one kind at a time
                # rule, each read from the provider's own
                # schema for the lane.
                # The studio reorganization (2026-12-19) adds
                # two more reference kinds (MIDI files and
                # plain files such as subtitles), their caps,
                # and a minimum counted across all kinds for
                # lanes that take one file of either of two
                # kinds, the voice changer being the first.
                allowed = ({"references"} if kind == "image" else
                           {"references", "reference_total",
                            "max_images", "max_videos", "max_audios",
                            "max_midis", "max_files",
                            "min_audios", "min_videos", "min_total",
                            "exclusive_refs"}
                           if kind == "audio" else
                           {"end_frame", "references", "reference_total"})
                if not isinstance(inputs, dict) or set(inputs) - allowed:
                    raise ValueError(
                        f"{kind} {lane} inputs are not supported")
                refs = inputs.get("references")
                if kind == "image":
                    if refs is not None and (
                            not isinstance(refs, int)
                            or isinstance(refs, bool) or refs <= 0):
                        raise ValueError(
                            f"{kind} {lane} references are not supported")
                elif not isinstance(refs or (), tuple) \
                        or len(set(refs or ())) != len(refs or ()) \
                        or not set(refs or ()) <= {"images", "videos",
                                                   "audios", "midis",
                                                   "files"}:
                    raise ValueError(
                        f"{kind} {lane} references are not supported")
                total = inputs.get("reference_total")
                if total is not None and (
                        not isinstance(total, int)
                        or isinstance(total, bool) or total <= 0):
                    raise ValueError(
                        f"{kind} {lane} reference total is bad")
                for cap_key in ("max_images", "max_videos",
                                "max_audios", "max_midis",
                                "max_files", "min_audios",
                                "min_videos", "min_total"):
                    cap = inputs.get(cap_key)
                    if cap is not None and (
                            not isinstance(cap, int)
                            or isinstance(cap, bool) or cap <= 0):
                        raise ValueError(
                            f"{kind} {lane} {cap_key} is bad")
                if "exclusive_refs" in inputs and not isinstance(
                        inputs["exclusive_refs"], bool):
                    raise ValueError(
                        f"{kind} {lane} exclusive refs is bad")
            ids = []
            legacies = []
            for record in entry.get("controls") or ():
                _check_record(record, f"{kind} {lane}")
                if record["id"] in ids:
                    raise ValueError(f"{kind} {lane} repeats {record['id']}")
                ids.append(record["id"])
                if record.get("legacy"):
                    if record["legacy"] in legacies:
                        raise ValueError(
                            f"{kind} {lane} repeats a legacy field")
                    legacies.append(record["legacy"])
            for record in entry.get("controls") or ():
                for key in ("requires", "conflicts"):
                    for cond in record.get(key) or ():
                        if cond.get("control") is not None \
                                and cond["control"] not in ids:
                            raise ValueError(
                                f"{kind} {lane} names a setting it lacks")
    return True


def _public_record(record):
    out = {}
    for key in ("id", "type", "label", "help", "group", "default", "send_default",
                "optional", "min", "max", "step", "max_chars"):
        if key in record:
            out[key] = record[key]
    out.setdefault("group", "details")
    out.setdefault("optional", False)
    if record.get("options"):
        out["options"] = [{"value": value, "label": label}
                          for value, label in record["options"]]
    for key in ("modes", "resolutions", "sizes"):
        if record.get(key):
            out[key] = list(record[key])
    return out


def _public(kind, lane, registry=None):
    out = {
        "controls_version": CONTROLS_VERSION,
        "control_fields": [
            _public_record(record)
            for record in _records(kind, lane, registry)],
    }
    entry = _registry(kind, registry).get(lane)
    if entry is not None and "inputs" in entry:
        inputs = entry["inputs"] or {}
        served = {}
        if inputs.get("end_frame"):
            served["end_frame"] = True
        if inputs.get("references"):
            served["references"] = (inputs["references"] if kind == "image"
                                    else list(inputs["references"]))
        if inputs.get("reference_total"):
            served["reference_total"] = inputs["reference_total"]
        for cap_key in ("max_images", "max_videos", "max_audios",
                        "max_midis", "max_files",
                        "min_audios", "min_videos", "min_total"):
            if inputs.get(cap_key):
                served[cap_key] = inputs[cap_key]
        if inputs.get("exclusive_refs"):
            served["exclusive_refs"] = True
        out["inputs"] = served
    if entry is not None and entry.get("prompt_max"):
        out["prompt_max_chars"] = entry["prompt_max"]
    return out


def video_entry(lane, registry=None):
    """The private migrated entry for one video lane, or None."""
    return _registry("video", registry).get(lane)


def image_entry(lane, registry=None):
    """The private migrated entry for one image lane, or None."""
    return _registry("image", registry).get(lane)


def public_video(lane, registry=None):
    return _public("video", lane, registry)


def public_image(lane, registry=None):
    return _public("image", lane, registry)


def audio_entry(lane, registry=None):
    """The private migrated entry for one audio lane, or None."""
    return _registry("audio", registry).get(lane)


def public_audio(lane, registry=None):
    return _public("audio", lane, registry)


def threed_entry(lane, registry=None):
    """The private entry for one 3D lane, or None."""
    return _registry("threed", registry).get(lane)


def public_threed(lane, registry=None):
    return _public("threed", lane, registry)


def _refuse():
    raise ControlError("This model does not take that setting.")


def _coerce(record, value):
    kind = record["type"]
    if kind == "toggle":
        if not isinstance(value, bool):
            _refuse()
        return value
    if kind == "select":
        for option, _label in record.get("options") or ():
            if type(value) is type(option) and value == option:
                return value
        _refuse()
    if kind == "text":
        if not isinstance(value, str):
            _refuse()
        value = value.strip()
        if len(value) > record["max_chars"]:
            raise ControlError("That setting is too long for this model.")
        return value
    if isinstance(value, bool):
        _refuse()
    if kind == "int" and not isinstance(value, int):
        _refuse()
    if kind == "number" and not isinstance(value, (int, float)):
        _refuse()
    if not math.isfinite(value):
        _refuse()
    if record.get("min") is not None and value < record["min"]:
        _refuse()
    if record.get("max") is not None and value > record["max"]:
        _refuse()
    if record.get("step"):
        start = record.get("min") or 0
        steps = (value - start) / record["step"]
        if abs(steps - round(steps)) > 1e-9:
            _refuse()
    return value


def _applies(record, facts):
    for key, fact in (("modes", "mode"),
                     ("resolutions", "resolution"),
                     ("sizes", "size")):
        if record.get(key) and facts.get(fact) not in record[key]:
            return False
    return True


def _matches(cond, facts, values):
    if "control" in cond:
        if cond["control"] not in values:
            return False
        value = values[cond["control"]]
    else:
        if cond["fact"] not in facts:
            return False
        value = facts[cond["fact"]]
    if "is" in cond:
        return type(value) is type(cond["is"]) and value == cond["is"]
    if "in" in cond:
        return any(type(value) is type(item) and value == item
                   for item in cond["in"])
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if "min" in cond:
        return value >= cond["min"]
    return value <= cond["max"]


def _validate(kind, lane, body, facts=None, registry=None):
    facts = dict(facts or {})
    raw = (body or {}).get("controls")
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ControlError(
            "Those settings could not be read. Pick them again.")
    records = _records(kind, lane, registry)
    by_id = {record["id"]: record for record in records}
    if set(raw) - set(by_id):
        _refuse()
    picked = dict(raw)
    for record in records:
        legacy = record.get("legacy")
        if not legacy or (body or {}).get(legacy) is None:
            continue
        old = _coerce(record, body[legacy])
        if record["type"] == "text" and not old:
            continue
        if record["id"] in picked \
                and _coerce(record, picked[record["id"]]) != old:
            raise ControlError(
                "Those settings disagree. Pick them again.")
        picked[record["id"]] = old
    values = {}
    for record in records:
        cid = record["id"]
        if not _applies(record, facts):
            if cid in picked:
                raise ControlError(
                    "This model does not take that setting "
                    "with the size you picked.")
            continue
        if cid in picked:
            value = _coerce(record, picked[cid])
            if record["type"] == "text" and not value:
                if not record.get("optional"):
                    _refuse()
                continue
            values[cid] = value
        elif record.get("send_default") and "default" in record:
            values[cid] = _coerce(record, record["default"])
        elif not record.get("optional") and "default" not in record:
            raise ControlError(
                "Pick every setting this model needs first.")
    for record in records:
        cid = record["id"]
        if cid not in values:
            continue
        if any(not _matches(cond, facts, values)
               for cond in record.get("requires") or ()):
            _refuse()
        if any(_matches(cond, facts, values)
               for cond in record.get("conflicts") or ()):
            _refuse()
        if facts.get("chained") \
                and record.get("chain") == "refuse_chained":
            raise ControlError(
                "That setting works on a single clip only.")
        if record.get("chain") == "increment" \
                and record.get("max") is not None:
            last = values[cid] + max(int(facts.get("segments") or 1) - 1, 0)
            if last > record["max"]:
                _refuse()
    return values


def validate_video(lane, body, facts=None, registry=None):
    return _validate("video", lane, body, facts, registry)


def validate_image(lane, body, facts=None, registry=None):
    return _validate("image", lane, body, facts, registry)


def validate_audio(lane, body, facts=None, registry=None):
    return _validate("audio", lane, body, facts, registry)


def validate_threed(lane, body, facts=None, registry=None):
    return _validate("threed", lane, body, facts, registry)


def gate_text_values(kind, lane, values, registry=None):
    """User words in settings, for the create content gate."""
    return tuple(
        values[record["id"]]
        for record in _records(kind, lane, registry)
        if record.get("gate_text") and values.get(record["id"]))


def apply_controls(payload, kind, lane, values, builder_key,
                   segment_index=0, registry=None):
    """Set declared scalar fields on a payload a builder built.

    The builder still owns its endpoint, media and mode. A
    field the builder already set another way raises before
    anything is sent, so a hard coded value and a user pick
    are reconciled in the builder, never overwritten here.
    """
    records = {record["id"]: record
               for record in _records(kind, lane, registry)}
    effective = dict(values or {})
    # A job made before its lane was migrated can carry an
    # empty snapshot into a later chain segment. Unrestricted
    # defaults the route always took still ride, while a
    # mode or size default needs the validated snapshot.
    for record in records.values():
        if record["id"] not in effective \
                and record.get("send_default") \
                and "default" in record \
                and not any(record.get(key) for key in (
                    "modes", "resolutions", "sizes")):
            effective[record["id"]] = record["default"]
    for cid, value in effective.items():
        record = records.get(cid)
        if record is None:
            raise ValueError(f"{lane} has no setting {cid}")
        chain = record.get("chain", "same")
        if chain == "drop" or (chain == "first" and segment_index):
            continue
        if chain == "refuse_chained" and segment_index:
            raise ValueError(f"{lane} {cid} cannot ride a chain")
        submit = record.get("submit")
        if not submit:
            raise ValueError(f"{lane} {cid} has no submit field")
        builders = submit["builder"]
        if builder_key not in (
                (builders,) if isinstance(builders, str) else builders):
            raise ValueError(f"{lane} {cid} belongs to another builder")
        if chain == "increment":
            value = value + segment_index
        value_map = submit.get("value_map") or {}
        for key, mapped in value_map.items():
            if type(value) is type(key) and value == key:
                value = mapped
                break
        field = submit["field"]
        path = (field,) if isinstance(field, str) else tuple(field)
        target = payload
        for part in path[:-1]:
            target = target.setdefault(part, {})
            if not isinstance(target, dict):
                raise ValueError(f"{lane} {cid} submit path is taken")
        if path[-1] in target and target[path[-1]] != value:
            raise ValueError(f"{lane} {cid} fights a builder field")
        target[path[-1]] = value
    return payload

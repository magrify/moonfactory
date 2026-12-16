"""Shared model settings for Moonfactory.

One small delta overlay beside the lane tables that already
own lengths, sizes, prices and submit builders. A lane with
no entry here behaves as it does today, apart from an empty
settings list in the served config and an empty settings
object on a new job. No lane is migrated yet. Later waves
add one verified family at a time, and a setting is only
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
VIDEO_CONTROLS = {}
IMAGE_CONTROLS = {}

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


class ControlError(ValueError):
    """A settings refusal whose words may reach a customer."""


def _registry(kind, registry):
    if registry is not None:
        return registry
    return VIDEO_CONTROLS if kind == "video" else IMAGE_CONTROLS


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
    # Version one sells no paid setting. A priced add on or a
    # rate variant lands with its pricing wave and its own
    # hold and settlement tests, never as data alone.
    if record.get("billing", {"kind": "included"}) != {"kind": "included"}:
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
                or not isinstance(submit.get("builder"), str) \
                or not submit.get("field"):
            raise ValueError(f"{where} submit record is not supported")
        field = submit["field"]
        if not (isinstance(field, str)
                or (isinstance(field, tuple) and field
                    and all(isinstance(part, str) and part
                            for part in field))):
            raise ValueError(f"{where} submit field is not supported")
    if "default" in record:
        _coerce(record, record["default"])


def validate_schema(video=None, image=None):
    """Fail on a schema a later wave could serve by mistake."""
    for kind, registry in (("video", _registry("video", video)),
                           ("image", _registry("image", image))):
        if not isinstance(registry, dict):
            raise ValueError(f"{kind} settings must be a record")
        for lane, entry in registry.items():
            if not isinstance(entry, dict) \
                    or set(entry) - {"controls"}:
                raise ValueError(f"{kind} {lane} entry is not supported")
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
    return {
        "controls_version": CONTROLS_VERSION,
        "control_fields": [
            _public_record(record)
            for record in _records(kind, lane, registry)],
    }


def public_video(lane, registry=None):
    return _public("video", lane, registry)


def public_image(lane, registry=None):
    return _public("image", lane, registry)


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
    for cid, value in (values or {}).items():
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
        if submit["builder"] != builder_key:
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

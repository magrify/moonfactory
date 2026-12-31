"""Facebook Pages app repoint (2026-12-30): adds
FACEBOOK_PAGES_APP_ID and FACEBOOK_PAGES_APP_SECRET to the
moonfactory-providers bundle and repoints META_APP_ID /
META_APP_SECRET at the same Pages-app pair, so the factory's
Facebook connect flow (which reads the META pair) runs on
the new "Manage everything on your Page" app and the plain
Facebook Login app goes dormant. Every other entry is
preserved untouched.

Method is the established in-secret one (same shape as
scratch/tiktok_secret_set_driver.py): the bundle's current
values are harvested sealed under a one-time key (values
exist in this process's memory only, never printed,
logged, or written to disk), the two new values are read
from stdin (never argv, never echoed), the bundle is
rewritten in a single overwrite call, and only key NAMES,
counts, and in-memory equality booleans are printed.

MODAL SPEND: NONE AUTHORIZED. No generation, no Meta
submission, no connect attempt.

Usage:
  printf '%s\n%s\n' "$FACEBOOK_PAGES_APP_ID" \
    "$FACEBOOK_PAGES_APP_SECRET" | \
    mf-venv/bin/python scratch/facebook_pages_repoint_driver.py
"""

import asyncio
import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from nacl.public import PrivateKey, SealedBox  # noqa: E402

import vault_rotation_probe_app as probe  # noqa: E402

PROVIDERS = "moonfactory-providers"
NEW_KEYS = ("FACEBOOK_PAGES_APP_ID", "FACEBOOK_PAGES_APP_SECRET")
REPOINT_KEYS = ("META_APP_ID", "META_APP_SECRET")


async def _names(secret_name: str) -> set:
    from modal.secret import _Secret

    sec = _Secret.from_name(secret_name)
    return await sec._get_keys(refresh=True)


def names(secret_name: str) -> set:
    return asyncio.run(_names(secret_name))


async def _create(secret_name: str, env_dict: dict,
                  overwrite: bool) -> None:
    from modal.secret import _Secret

    await _Secret._create_deployed(
        secret_name, env_dict, overwrite=overwrite)


def create(secret_name: str, env_dict: dict,
           overwrite: bool) -> None:
    asyncio.run(_create(secret_name, env_dict, overwrite))


def main() -> None:
    lines = sys.stdin.read().splitlines()
    if len(lines) < 2 or not lines[0].strip() \
            or not lines[1].strip():
        print("ABORT: expected the two new values on stdin "
              "(pages app id line 1, pages app secret line 2)")
        return
    pages_pair = {NEW_KEYS[0]: lines[0].strip(),
                  NEW_KEYS[1]: lines[1].strip()}

    before = names(PROVIDERS)
    print(f"providers key count before: {len(before)}")
    already = [k for k in NEW_KEYS if k in before]
    if already:
        print(f"ABORT: already present, nothing to do: "
              f"{already}")
        return
    missing = [k for k in REPOINT_KEYS if k not in before]
    if missing:
        print(f"ABORT: repoint targets missing: {missing}")
        return

    one_time = PrivateKey.generate()
    pub_b64 = base64.b64encode(
        bytes(one_time.public_key)).decode()
    with probe.app.run():
        sealed = probe.harvest.remote(pub_b64, sorted(before))
    absent = [n for n, v in sealed.items() if v is None]
    if absent:
        print(f"ABORT: values missing in container for: "
              f"{absent}")
        return
    box = SealedBox(one_time)
    bundle = {n: box.decrypt(base64.b64decode(v)).decode()
              for n, v in sealed.items()}
    assert set(bundle) == before
    print(f"harvest complete: {len(bundle)} values recovered "
          "in memory")

    merged = dict(bundle)
    merged.update(pages_pair)
    # The repoint: the META pair becomes the Pages pair.
    merged[REPOINT_KEYS[0]] = pages_pair[NEW_KEYS[0]]
    merged[REPOINT_KEYS[1]] = pages_pair[NEW_KEYS[1]]
    pair_equal = (
        merged[REPOINT_KEYS[0]] == pages_pair[NEW_KEYS[0]]
        and merged[REPOINT_KEYS[1]] == pages_pair[NEW_KEYS[1]])
    print("in-memory check, META pair equals Pages pair "
          f"after merge: {pair_equal}")

    create(PROVIDERS, merged, overwrite=True)
    after = names(PROVIDERS)
    expected = before | set(NEW_KEYS)
    assert after == expected, (
        f"name mismatch: missing={expected - after} "
        f"extra={after - expected}")
    print(f"providers rewritten: {len(before)} -> "
          f"{len(after)} keys")
    for k in NEW_KEYS + REPOINT_KEYS:
        print(f"  {k}: present={k in after}")
    for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET",
              "THREADS_APP_ID", "THREADS_APP_SECRET",
              "INSTAGRAM_APP_ID", "INSTAGRAM_APP_SECRET"):
        print(f"  coexists {k}: present={k in after}")


if __name__ == "__main__":
    main()

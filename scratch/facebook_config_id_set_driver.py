"""Facebook Login for Business config id setter
(2026-12-30): adds META_FACEBOOK_CONFIG_ID to the
moonfactory-providers bundle so the factory's Facebook
connect start route can build the Login for Business
dialog URL (config_id replaces scope) for the Pages app
3922698874572581. The configuration "Moonfactory
posting" (id 2424570041649217, User access token,
permissions pages_show_list, pages_manage_posts,
pages_read_engagement, pages_manage_metadata) was
created in the Meta console.

Method is the established in-secret one (same shape as
scratch/tiktok_secret_set_driver.py): the bundle's
current values are harvested sealed under a one-time
key (values exist in this process's memory only, never
printed, logged, or written to disk), the new value is
read from stdin (never argv, never echoed), the bundle
is rewritten in a single overwrite call, and only key
NAMES and counts are verified and printed.

MODAL SPEND: NONE AUTHORIZED. No generation, no Meta
submission, no connect attempt.

Usage:
  printf '%s\n' "$META_FACEBOOK_CONFIG_ID" | \
    mf-venv/bin/python \
    scratch/facebook_config_id_set_driver.py
"""

import asyncio
import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from nacl.public import PrivateKey, SealedBox  # noqa: E402

import vault_rotation_probe_app as probe  # noqa: E402

PROVIDERS = "moonfactory-providers"
NEW_KEYS = ("META_FACEBOOK_CONFIG_ID",)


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
    if len(lines) < 1 or not lines[0].strip():
        print("ABORT: expected the config id value on "
              "stdin (line 1)")
        return
    new_values = {NEW_KEYS[0]: lines[0].strip()}

    before = names(PROVIDERS)
    print(f"providers key count before: {len(before)}")
    already = [k for k in NEW_KEYS if k in before]
    if already:
        print(f"ABORT: already present, nothing to do: "
              f"{already}")
        return

    one_time = PrivateKey.generate()
    pub_b64 = base64.b64encode(
        bytes(one_time.public_key)).decode()
    with probe.app.run():
        sealed = probe.harvest.remote(pub_b64, sorted(before))
    missing = [n for n, v in sealed.items() if v is None]
    if missing:
        print(f"ABORT: values missing in container for: "
              f"{missing}")
        return
    box = SealedBox(one_time)
    bundle = {n: box.decrypt(base64.b64decode(v)).decode()
              for n, v in sealed.items()}
    assert set(bundle) == before
    print(f"harvest complete: {len(bundle)} values recovered "
          "in memory")

    merged = dict(bundle)
    merged.update(new_values)
    create(PROVIDERS, merged, overwrite=True)
    after = names(PROVIDERS)
    expected = before | set(NEW_KEYS)
    assert after == expected, (
        f"name mismatch: missing={expected - after} "
        f"extra={after - expected}")
    print(f"providers rewritten: {len(before)} -> "
          f"{len(after)} keys")
    for k in NEW_KEYS:
        print(f"  {k}: present={k in after}")
    for k in ("META_APP_ID", "META_APP_SECRET",
              "FACEBOOK_PAGES_APP_ID",
              "FACEBOOK_PAGES_APP_SECRET",
              "INSTAGRAM_APP_ID", "INSTAGRAM_APP_SECRET",
              "THREADS_APP_ID", "THREADS_APP_SECRET",
              "TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET"):
        print(f"  coexists {k}: present={k in after}")


if __name__ == "__main__":
    main()

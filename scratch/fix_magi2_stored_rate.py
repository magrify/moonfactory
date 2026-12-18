"""One-off stored-rate fix for the 2026-12-18 all-providers
sweep (MAGI-2).

The live rate table in the moonfactory-meta Dict merges over
pricing.py's seeds per cell, and MAGI-2's stored cell still
carries the dead route's value (the old FrameHush flat-23c
worst-case row, 5.75c/s), which shadows the new seed at quote
and settle time. The account's live MAGI-2 route is
dmc-magi-2 at a flat $0.07 per second (pricing.py's seed,
7.0c/s at 1080p). This replaces the lane's stored cell with
the new seed and leaves every other model and the table
timestamp untouched.

Run:  ~/workspace/mf-venv/bin/python scratch/fix_magi2_stored_rate.py
"""

import modal

NEW = {
    "magi2": {"1080p": 7.0},
}


def main() -> None:
    meta = modal.Dict.from_name("moonfactory-meta")
    table = meta.get("provider_rates")
    if not table or "rates" not in table:
        print("no stored table; the seeds govern, nothing to fix")
        return
    rates = dict(table.get("rates") or {})
    for lane, cells in NEW.items():
        print(lane, "before:", rates.get(lane))
        rates[lane] = dict(cells)
    meta["provider_rates"] = {
        "rates": rates,
        "updated_at": table.get("updated_at"),
    }
    back = (meta.get("provider_rates") or {}).get("rates") or {}
    for lane, cells in NEW.items():
        assert back.get(lane) == cells, (lane, back.get(lane))
        print(lane, "after:", back[lane])
    print("stored rate fixed for magi2")


if __name__ == "__main__":
    main()

"""Stored-rate fix for 2026-12-10 FrameHush reroutes. Run after deploy.
MODAL SPEND: NONE AUTHORIZED (Dict write only, normal ship step)."""
import modal
NEW = {
    "kling4": {"720p": 3.6, "1080p": 4.3, "4K": 44.1},
    "happywan": {"480p": 3.0, "720p": 6.0, "1080p": 9.0},
    "wan3": {"480p": 2.0, "720p": 2.8, "1080p": 3.7},
    "magi2": {"1080p": 5.75},
}
def main():
    meta = modal.Dict.from_name("moonfactory-meta")
    table = meta.get("provider_rates")
    if not table or "rates" not in table:
        print("no stored table; seeds govern"); return
    rates = dict(table.get("rates") or {})
    for lane, cells in NEW.items():
        print(lane, "before:", rates.get(lane)); rates[lane] = dict(cells)
    meta["provider_rates"] = {"rates": rates, "updated_at": table.get("updated_at")}
    back = (meta.get("provider_rates") or {}).get("rates") or {}
    for lane, cells in NEW.items():
        assert back.get(lane) == cells, (lane, back.get(lane))
        print(lane, "after:", back[lane])
if __name__ == "__main__":
    main()

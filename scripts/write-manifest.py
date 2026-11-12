"""Write data/manifest.json: what's in data/ and when it changed, so the app can check one small file first."""
import datetime
import hashlib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def entry(name):
    path = DATA / name
    raw = path.read_bytes()
    return {"file": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def main():
    game = json.loads((DATA / "gamedata.json").read_text())
    events = json.loads((DATA / "events.json").read_text())
    manifest = {
        "schema": 1,
        "generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "gamedata": entry("gamedata.json") | {"meta": game.get("meta", {})},
        "events": entry("events.json") | {"updated": events.get("updated"), "count": len(events.get("events", []))},
    }
    (DATA / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print("Wrote data/manifest.json")


if __name__ == "__main__":
    main()

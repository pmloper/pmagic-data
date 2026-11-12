"""Write data/events.json: Pokémon GO events that are on now or start in the next 15 days.

Source: ScrapedDuck (https://github.com/bigfoott/ScrapedDuck), which publishes LeekDuck's event calendar
(https://leekduck.com/events/) as JSON. Times are local to the player (no time zone), as in the game.
"""
import datetime
import json
import pathlib
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
TARGET = ROOT / "data/events.json"
SOURCE = "https://raw.githubusercontent.com/bigfoott/ScrapedDuck/data/events.json"
DAYS_AHEAD = 15


def names(items):
    return [i.get("name") for i in items or [] if i.get("name")]


def main():
    with urllib.request.urlopen(urllib.request.Request(SOURCE, headers={"User-Agent": "pmagic-data"}), timeout=60) as r:
        raw = json.loads(r.read())
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    horizon = now + datetime.timedelta(days=DAYS_AHEAD)
    out = []
    for e in raw:
        start, end = e.get("start"), e.get("end")
        if not start or not end:
            continue
        s = datetime.datetime.fromisoformat(start.replace("Z", ""))
        t = datetime.datetime.fromisoformat(end.replace("Z", ""))
        if t < now - datetime.timedelta(days=1) or s > horizon:
            continue
        x = e.get("extraData") or {}
        item = {"name": e.get("name"), "type": e.get("eventType"), "start": start, "end": end, "link": e.get("link")}
        if "raidbattles" in x:
            item["bosses"] = names(x["raidbattles"].get("bosses"))
        if "communityday" in x:
            cd = x["communityday"]
            item["spawns"] = names(cd.get("spawns"))
            item["bonuses"] = [b.get("text") for b in cd.get("bonuses") or [] if b.get("text")]
            item["notes"] = cd.get("bonusDisclaimers") or []
            item["shinies"] = names(cd.get("shinies"))
        if "spotlight" in x:
            sp = x["spotlight"]
            item["spawns"] = names(sp.get("list")) or names([sp])
            if sp.get("bonus"):
                item["bonuses"] = [sp["bonus"]]
        if "breakthrough" in x:
            item["rewards"] = names(x["breakthrough"].get("list"))
        out.append(item)
    out.sort(key=lambda i: i["start"])
    TARGET.write_text(json.dumps({"source": "LeekDuck via ScrapedDuck", "updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                  "events": out}, ensure_ascii=False, indent=1) + "\n")
    print(f"Wrote {TARGET}: {len(out)} events in the next {DAYS_AHEAD} days")


if __name__ == "__main__":
    main()

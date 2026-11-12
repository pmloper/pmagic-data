# pmagic-data

Public data files for the PogoMagic app, refreshed every Sunday evening by a scheduled workflow
(`.github/workflows/weekly.yml`; run it by hand from the Actions tab any time).

| File | What | Source |
|---|---|---|
| `data/gamedata.json` | Species, moves, stats, PvPoke league rankings, Max battle data | [PvPoke](https://github.com/pvpoke/pvpoke) (MIT) and the Pokémon GO Game Master via [PokeMiners](https://github.com/PokeMiners/game_masters) |
| `data/events.json` | Events on now or in the next 15 days (raids, Community Days, Spotlight Hours, Max battles…) | [LeekDuck](https://leekduck.com/events/) via [ScrapedDuck](https://github.com/bigfoott/ScrapedDuck) |
| `data/manifest.json` | Size and SHA-256 of each file, so the app downloads only what changed | — |

Nothing here is private: it's all built from public data. No player data is ever written to this repository.

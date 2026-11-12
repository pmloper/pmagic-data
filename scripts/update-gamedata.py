#!/usr/bin/env python3
"""Regenerate app/src/main/assets/gamedata.json from public Pokémon GO data.

Sources (both fetched from raw.githubusercontent.com):
  * PvPoke GameMaster + overall league and current format/cup rankings (MIT, https://github.com/pvpoke/pvpoke):
    species list, display names, forms, base stats, learnsets (incl. elite/legacy), PvP move stats,
    and the PvP meta used by the PvP engine.
  * PokeMiners game_masters (https://github.com/PokeMiners/game_masters, "educational use"):
    PvE (raid) move power/energy/timing, the type chart, CP multipliers, power-up costs,
    weather boosts, friendship bonuses, battle constants, Max move upgrade costs and the
    Gigantamax roster.

The game data belongs to Niantic / The Pokémon Company; this bundle is for private use.
Usage: python3 scripts/update-gamedata.py [--pvpoke-ref REF] [--gm-ref REF]
"""
import argparse
import datetime
import hashlib
import json
import math
import pathlib
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
TARGET = ROOT / "data/gamedata.json"
PVPOKE = "https://raw.githubusercontent.com/pvpoke/pvpoke/{ref}/src/data/{path}"
GM = "https://raw.githubusercontent.com/PokeMiners/game_masters/{ref}/latest/{path}"
LEAGUES = {"500": "rankings-500.json", "1500": "rankings-1500.json",
           "2500": "rankings-2500.json", "10000": "rankings-10000.json"}
# Every ranked Pokémon is kept: the scan panel shows a PvPoke rank and moveset even for off-meta ones.
RANKINGS_KEPT = None

# GM attackScalar order (POKEMON_TYPE enum order).
GM_TYPES = ["normal", "fighting", "flying", "poison", "ground", "rock", "bug", "ghost", "steel",
            "fire", "water", "grass", "electric", "psychic", "ice", "dragon", "dark", "fairy"]

# Max move power by level (1-3). Not in the Game Master; community-documented values.
MAX_ATTACK_POWER = [250, 300, 350]
GMAX_POWER = [350, 400, 450]
# G-Max move per species (vfx name in the GM -> species). Not keyed in the GM itself.
GMAX_BY_VFX = {
    "gmax_vinelash": ("VENUSAUR", "Vine Lash"),
    "gmax_wildfire": ("CHARIZARD", "Wildfire"),
    "gmax_cannonade": ("BLASTOISE", "Cannonade"),
    "gmax_befuddle": ("BUTTERFREE", "Befuddle"),
    "gmax_voltcrash": ("PIKACHU", "Volt Crash"),
    "gmax_goldrush": ("MEOWTH", "Gold Rush"),
    "gmax_chistrike": ("MACHAMP", "Chi Strike"),
    "gmax_terror": ("GENGAR", "Terror"),
    "gmax_foamburst": ("KINGLER", "Foam Burst"),
    "gmax_resonance": ("LAPRAS", "Resonance"),
    "gmax_cuddle": ("EEVEE", "Cuddle"),
    "gmax_replenish": ("SNORLAX", "Replenish"),
    "gmax_malodor": ("GARBODOR", "Malodor"),
    "gmax_meltdown": ("MELMETAL", "Meltdown"),
    "gmax_drumsolo": ("RILLABOOM", "Drum Solo"),
    "gmax_fireball": ("CINDERACE", "Fireball"),
    "gmax_hydrosnipe": ("INTELEON", "Hydrosnipe"),
    "gmax_windrage": ("CORVIKNIGHT", "Wind Rage"),
    "gmax_gravitas": ("ORBEETLE", "Gravitas"),
    "gmax_stonesurge": ("DREDNAW", "Stonesurge"),
    "gmax_volcalith": ("COALOSSAL", "Volcalith"),
    "gmax_tartness": ("FLAPPLE", "Tartness"),
    "gmax_sweetness": ("APPLETUN", "Sweetness"),
    "gmax_sandblast": ("SANDACONDA", "Sandblast"),
    "gmax_stun_shock": ("TOXTRICITY", "Stun Shock"),
    "gmax_centiferno": ("CENTISKORCH", "Centiferno"),
    "gmax_smite": ("HATTERENE", "Smite"),
    "gmax_snooze": ("GRIMMSNARL", "Snooze"),
    "gmax_finale": ("ALCREMIE", "Finale"),
    "gmax_steelsurge": ("COPPERAJAH", "Steelsurge"),
    "gmax_depletion": ("DURALUDON", "Depletion"),
    "gmax_oneblow": ("URSHIFU", "One Blow"),
    "gmax_rapidflow": ("URSHIFU_RAPID", "Rapid Flow"),
}


def fetch(url):
    with urllib.request.urlopen(url, timeout=120) as response:
        raw = response.read()
    return raw, hashlib.sha256(raw).hexdigest()


def gm_type(value):
    return value.replace("POKEMON_TYPE_", "").lower()


def pretty(name):
    return name.replace("_", " ").title()


def half_level_cpm(cpm):
    """GM lists CPM per whole level; half levels use the game's interpolation."""
    out = []
    for i, value in enumerate(cpm):
        out.append(round(value, 8))
        if i + 1 < len(cpm):
            out.append(round(math.sqrt((value ** 2 + cpm[i + 1] ** 2) / 2), 8))
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pvpoke-ref", default="master")
    parser.add_argument("--gm-ref", default="master")
    parser.add_argument("--out", default=None, help="where to write gamedata.json")
    args = parser.parse_args()
    global TARGET
    if args.out:
        TARGET = pathlib.Path(args.out).resolve()

    pv_raw, pv_sha = fetch(PVPOKE.format(ref=args.pvpoke_ref, path="gamemaster.json"))
    gm_raw, gm_sha = fetch(GM.format(ref=args.gm_ref, path="latest.json"))
    gm_stamp = fetch(GM.format(ref=args.gm_ref, path="timestamp.txt"))[0].decode().strip()
    pv = json.loads(pv_raw)
    gm = json.loads(gm_raw)
    templates = {t["templateId"]: t["data"] for t in gm}

    # ---- GM: moves -------------------------------------------------------
    pve_moves = {}
    for tid, data in templates.items():
        ms = data.get("moveSettings")
        if not ms or "_MOVE_" not in tid:
            continue
        key = tid.split("_MOVE_", 1)[1]
        pve_moves[key] = {
            "type": gm_type(ms["pokemonType"]),
            "power": ms.get("power", 0.0),
            "energy": ms.get("energyDelta", 0),
            "durationMs": ms.get("durationMs", 0),
            "damageWindowStartMs": ms.get("damageWindowStartMs", 0),
        }

    # ---- PvPoke: moves (names + PvP stats) joined with PvE stats -------
    moves = {}
    unmatched_pve = []
    for m in pv["moves"]:
        mid = m["moveId"]
        fast = m.get("energyGain", 0) > 0 or m.get("energy", 0) == 0
        pve = pve_moves.get(mid + "_FAST") if fast else None
        pve = pve or pve_moves.get(mid) or pve_moves.get(mid + "_FAST")
        if pve is None and mid.startswith("HIDDEN_POWER_"):
            pve = dict(pve_moves.get("HIDDEN_POWER_FAST", {}), type=m["type"])
        if pve is None:
            unmatched_pve.append(mid)
        entry = {
            "name": m["name"],
            "type": m["type"],
            "fast": fast,
            "pvp": {"power": m["power"], "energy": m["energyGain"] if fast else m["energy"],
                    "turns": m.get("turns", 1)},
        }
        if m.get("buffs"):
            entry["pvp"]["buffs"] = m["buffs"]
            entry["pvp"]["buffTarget"] = m.get("buffTarget", "self")
            entry["pvp"]["buffChance"] = float(m.get("buffApplyChance", "1"))
        if pve and pve.get("durationMs"):
            entry["pve"] = {"power": pve["power"], "energy": pve["energy"],
                            "durationMs": pve["durationMs"], "damageWindowStartMs": pve["damageWindowStartMs"]}
        moves[mid] = entry

    # ---- GM: species extras by GM pokemonId ---------------------------
    gm_species = {}
    for tid, data in templates.items():
        ps = data.get("pokemonSettings")
        if not ps or not tid.startswith("V0"):
            continue
        dex = int(tid[1:5])
        form = ps.get("form") or ps["pokemonId"]
        gm_species.setdefault(dex, []).append({
            "pokemonId": ps["pokemonId"], "form": form,
            "heightM": ps.get("pokedexHeightM"), "weightKg": ps.get("pokedexWeightKg"),
            "breadGroup": ps.get("breadTierGroup"),
            "evolutions": [{"to": e["evolution"], "form": e.get("form"), "candy": e.get("candyCost")}
                           for e in ps.get("evolutionBranch", []) if e.get("evolution")],
            "thirdMove": ps.get("thirdMove", {}),
            "megaStats": [{"id": o.get("tempEvoId"), "atk": o["stats"]["baseAttack"],
                           "def": o["stats"]["baseDefense"], "hp": o["stats"]["baseStamina"]}
                          for o in ps.get("tempEvoOverrides", []) if o.get("stats")],
        })

    # Size bands (metres) per species/form, used for Showcase scoring.
    size_bands = {}
    for data in templates.values():
        ext = data.get("pokemonExtendedSettings")
        if ext and ext.get("sizeSettings"):
            size_bands[(ext["uniqueId"], ext.get("form"))] = ext["sizeSettings"]

    def gm_for(p):
        candidates = gm_species.get(p["dex"], [])
        if not candidates:
            return None
        base = candidates[0]["pokemonId"]
        tags = set(p.get("tags", []))
        sid = p["speciesId"]
        suffix = sid.split("_", 1)[1].upper() if "_" in sid else ""
        for c in candidates:
            # Compare the form part ("PUMPKABOO_AVERAGE" -> "AVERAGE") with PvPoke's suffix ("AVERAGE",
            # "ALOLAN" vs "ALOLA"); matching only the last letters picked the wrong form for long names.
            part = c["form"][len(base) + 1:] if c["form"].startswith(base + "_") else ""
            if suffix and part and (part.startswith(suffix[:5]) or suffix.startswith(part)):
                return c
        normal = [c for c in candidates if c["form"] in (base, base + "_NORMAL")]
        return (normal or candidates)[0]

    # ---- PvPoke: species ----------------------------------------------
    species = []
    for p in pv["pokemon"]:
        sid = p["speciesId"]
        tags = p.get("tags", [])
        if sid.endswith("_shadow") or "duplicate" in tags:
            continue  # shadow is an attribute of an owned Pokémon, not a separate species here
        g = gm_for(p)
        record = {
            "id": sid,
            "name": p["speciesName"],
            "dex": p["dex"],
            "types": [t for t in p["types"] if t != "none"],
            "atk": p["baseStats"]["atk"], "def": p["baseStats"]["def"], "hp": p["baseStats"]["hp"],
            "fast": p["fastMoves"], "charged": p["chargedMoves"],
            "elite": p.get("eliteMoves", []), "legacy": p.get("legacyMoves", []),
            # Moves a form gets automatically, e.g. a Super Max level Mega's "+" charged move while Mega Evolved.
            "extraCharged": p.get("extraChargedMoves", []),
            "tags": tags,
            "released": p.get("released", True) is not False,
            "family": (p.get("family") or {}).get("id"),
            "parent": (p.get("family") or {}).get("parent"),
            "evolutions": (p.get("family") or {}).get("evolutions", []),
            "thirdMoveStardust": p["thirdMoveCost"] if isinstance(p.get("thirdMoveCost"), int) and not isinstance(p.get("thirdMoveCost"), bool) else None,
            "shadowEligible": "shadoweligible" in tags or sid in pv.get("shadowPokemon", []),
            # PvPoke's default league build [level, atk, def, hp IV], used for meta opponents.
            "leagueIvs": {k[2:]: v for k, v in (p.get("defaultIVs") or {}).items() if k in ("cp500", "cp1500", "cp2500")},
        }
        if g:
            record["gmId"] = g["pokemonId"]
            bands = size_bands.get((g["pokemonId"], g["form"]))
            borrowed_scaled = False
            if bands is None and size_bands.get((g["pokemonId"], None)):
                # Form without its own bands: borrow the species' bands scaled to this form's base height.
                species_height = next((c["heightM"] for c in gm_species.get(p["dex"], [])
                                       if c["pokemonId"] == g["pokemonId"] and c["form"] in (g["pokemonId"], g["pokemonId"] + "_NORMAL")
                                       and c.get("heightM")), None)
                ratio = g["heightM"] / species_height if species_height and g.get("heightM") else 1.0
                bands = {k: (round(v * ratio, 4) if k.endswith("Bound") else v)
                         for k, v in size_bands[(g["pokemonId"], None)].items()}
                borrowed_scaled = abs(ratio - 1.0) > 1e-9
            derived = borrowed_scaled
            if bands and g.get("heightM") and "xxlScaleMultiplier" not in bands:
                ratio_xl = bands.get("xlUpperBound", 0) / g["heightM"]
                if not 1.3 < ratio_xl < 1.7:
                    # The form's own bands don't fit its height (copied from the base form): keep the usual
                    # multipliers of the species' bands, scaled to this form, and flag the result.
                    scale = g["heightM"] / (bands["xlUpperBound"] / 1.5)
                    bands = {k: (round(v * scale, 4) if k.endswith("Bound") else v) for k, v in bands.items()}
                    derived = True
            if g.get("heightM") and g.get("weightKg") and bands:
                record["size"] = {
                    "heightM": g["heightM"], "weightKg": g["weightKg"],
                    "xlUpperM": bands.get("xlUpperBound"), "xxlUpperM": bands.get("xxlUpperBound"),
                    # Size-locked species (Pumpkaboo/Gourgeist) scale by form multipliers instead.
                    "sizeLocked": "xxlScaleMultiplier" in bands,
                    "derivedBands": derived,
                }
            record["breadGroup"] = g["breadGroup"]
            record["thirdMoveCandy"] = g["thirdMove"].get("candyToUnlock")
            evolution_candy = {e["to"]: e["candy"] for e in g["evolutions"] if e["candy"]}
            if evolution_candy:
                record["evolutionCandy"] = evolution_candy
        species.append({k: v for k, v in record.items() if v is not None})

    # ---- GM: global tables -----------------------------------------------
    cpm = half_level_cpm(templates["PLAYER_LEVEL_SETTINGS"]["playerLevel"]["cpMultiplier"])
    upgrades = templates["POKEMON_UPGRADE_SETTINGS"]["pokemonUpgrades"]
    effectiveness = {}
    for tid, data in templates.items():
        te = data.get("typeEffective")
        if te:
            effectiveness[gm_type(te["attackType"])] = dict(zip(GM_TYPES, te["attackScalar"]))
    weather = {data["weatherAffinities"]["weatherCondition"].lower():
               [gm_type(t) for t in data["weatherAffinities"]["pokemonType"]]
               for data in templates.values() if "weatherAffinities" in data}
    friendship = sorted(data["friendshipMilestoneSettings"].get("attackBonusPercentage", 1.0)
                        for tid, data in templates.items() if tid.startswith("FRIENDSHIP_LEVEL_"))
    battle = templates["BATTLE_SETTINGS"]["battleSettings"]
    combat = templates["COMBAT_SETTINGS"]["combatSettings"]

    # ---- GM: Max battles ------------------------------------------------
    max_costs = {}
    for tid, data in templates.items():
        b = data.get("breadMoveLevelSettings")
        if b:
            def costs(rows):
                return [{"candy": r.get("candyCost", 0), "xlCandy": r.get("xlCandyCost", 0),
                         "maxParticles": r.get("mpCost", 0)} for r in rows]
            max_costs[b["group"]] = {"attack": costs(b.get("aSettings", [])),
                                     "guard": costs(b.get("bSettings", [])),
                                     "spirit": costs(b.get("cSettings", []))}
    # The game's own type -> Max move mapping (later VN_BM ids reuse types for signature moves).
    type_move_ids = {m["move"]: gm_type(m["type"])
                     for m in templates["BREAD_MOVE_MAPPING_SETTINGS"]["breadMoveMappings"]["mappings"]}
    max_type_moves = {}
    gmax_moves = {}
    for tid, data in templates.items():
        ms = data.get("moveSettings")
        if not ms or not tid.startswith("VN_BM_"):
            continue
        vfx = ms.get("vfxName", "")
        if tid in type_move_ids:
            max_type_moves[type_move_ids[tid]] = pretty(vfx)
        elif vfx in GMAX_BY_VFX:
            owner, name = GMAX_BY_VFX[vfx]
            gmax_moves[owner] = {"name": "G-Max " + name, "type": gm_type(ms["pokemonType"])}
    gmax_roster = sorted({p["pokemonId"] for p in templates["BREAD_SHARED_SETTINGS"]["breadSettings"]
                          .get("allowedSourdoughPokemon", []) if p.get("breadMode") == "BREAD_DOUGH_MODE"})

    # ---- PvPoke: league meta ---------------------------------------------
    rankings = {}
    for cap, path in LEAGUES.items():
        raw, _ = fetch(PVPOKE.format(ref=args.pvpoke_ref, path="rankings/all/overall/" + path))
        rankings[cap] = [{"id": r["speciesId"], "moveset": r["moveset"], "score": r["score"]}
                         for r in json.loads(raw)[:RANKINGS_KEPT]]

    # ---- PvPoke: current formats (Mega leagues, specialty cups) -------------
    # Same cup id + CP as PvPoke's site; only rankings for formats it shows (no "custom", no hidden rankings).
    cups = []
    for f in pv.get("formats", []):
        if not f.get("showFormat") or f.get("hideRankings") or f.get("cup") in ("custom", "all"):
            continue
        try:
            raw, _ = fetch(PVPOKE.format(ref=args.pvpoke_ref, path=f"rankings/{f['cup']}/overall/rankings-{f['cp']}.json"))
        except Exception as e:  # a format listed before its rankings exist
            print(f"  skipped format {f.get('title')}: {e}")
            continue
        cups.append({"key": f"{f['cup']}-{f['cp']}", "title": f["title"], "cup": f["cup"], "cp": f["cp"],
                     "rankings": [{"id": r["speciesId"], "moveset": r.get("moveset", []), "score": r["score"]}
                                  for r in json.loads(raw)]})

    data = {
        "meta": {
            "generatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
            "pvpoke": {"ref": args.pvpoke_ref, "timestamp": pv.get("timestamp"), "sha256": pv_sha,
                       "license": "MIT (PvPoke)"},
            "gameMaster": {"ref": args.gm_ref, "batch": gm_stamp, "sha256": gm_sha,
                           "source": "PokeMiners/game_masters"},
            "maxMovePower": "community-documented (not in Game Master)",
        },
        "types": GM_TYPES,
        "effectiveness": effectiveness,
        "cpm": cpm,
        "upgrades": {
            "candy": upgrades["candyCost"], "stardust": upgrades["stardustCost"],
            "xlCandy": upgrades["xlCandyCost"], "xlFromLevel": upgrades["xlCandyMinPokemonLevel"],
            "maxLevel": upgrades["maxNormalUpgradeLevel"],
            "shadowStardust": upgrades["shadowStardustMultiplier"], "shadowCandy": upgrades["shadowCandyMultiplier"],
            "purifiedStardust": upgrades["purifiedStardustMultiplier"], "purifiedCandy": upgrades["purifiedCandyMultiplier"],
        },
        "weather": weather,
        "friendship": friendship,
        "battle": {
            "stab": battle["sameTypeAttackBonusMultiplier"],
            "shadowAttack": battle["shadowPokemonAttackBonusMultiplier"],
            "shadowDefense": battle["shadowPokemonDefenseBonusMultiplier"],
            "weatherBonus": templates["WEATHER_BONUS_SETTINGS"]["weatherBonusSettings"]["attackBonusMultiplier"],
            "energyPerHpLost": battle["energyDeltaPerHealthLost"],
            "enemyAttackIntervalS": battle["enemyAttackInterval"],
            "dodgeReduction": battle["dodgeDamageReductionPercent"],
            "pvpFastBonus": combat["fastAttackBonusMultiplier"],
            "pvpChargedBonus": combat["chargeAttackBonusMultiplier"],
        },
        "max": {
            "attackPower": MAX_ATTACK_POWER, "gmaxPower": GMAX_POWER,
            "typeMoves": max_type_moves, "gmaxMoves": gmax_moves, "gmaxRoster": gmax_roster,
            "costs": max_costs,
        },
        "moves": moves,
        "pokemon": species,
        "rankings": rankings,
        "cups": cups,
    }

    assert len(effectiveness) == 18 and all(len(v) == 18 for v in effectiveness.values())
    assert len(species) > 900 and len(moves) > 300 and len(cpm) > 100
    assert max_costs and max_type_moves and gmax_moves and gmax_roster
    legal = set(moves)
    assert all(set(p["fast"] + p["charged"]) <= legal for p in species)
    TARGET.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    no_pve = [m for m in unmatched_pve if not m.startswith("HIDDEN_POWER")]
    print(f"Wrote {TARGET}: {len(species)} species, {len(moves)} moves, "
          f"{len(cpm)} CPM steps, {len(gmax_moves)} G-Max moves, GM batch {gm_stamp}")
    if no_pve:
        print(f"Moves without PvE stats ({len(no_pve)}): {', '.join(sorted(no_pve))}", file=sys.stderr)


if __name__ == "__main__":
    main()

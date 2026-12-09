"""
Skull catalog for Halo MCC Archipelago.

SKULL_BITS  - global MCC bitmap bit per skull (shared pointer chain, all games).
              None = not yet scanned for that skull's game.
GAME_SKULLS - skulls per game; drives apworld item pool generation.

Multipliers:
  0.00x -> PERM_DISABLED: always forced off, never in item pool
  1.00x -> NON_SCORING:   in item pool, no score effect
  >1.00x -> scoring:      standard skullsanity skulls
"""

from __future__ import annotations

_CE: list[str] = [
    "Anger",
    "Black Eye",
    "Blind",
    "Catch",
    "Eye Patch",
    "Famine",
    "Fog",
    "Foreign",
    "Iron",
    "Mythic",
    "Recession",
    "That's Just... Wrong",
    "Thunderstorm",
    "Tough Luck",
]

_H2A: list[str] = [
    "Acrophobia",
    "Anger",
    "Assassins",
    "Bandana",
    "Black Eye",
    "Blind",
    "Bonded Pair",
    "Boom",
    "Catch",
    "Envy",
    "Eye Patch",
    "Famine",
    "Feather",
    "Fog",
    "Ghost",
    "Grunt Birthday Party",
    "Grunt Funeral",
    "Iron",
    "IWHBYD",
    "Jacked",
    "Malfunction",
    "Masterblaster",
    "Mythic",
    "Pinata",
    "Prophet Birthday Party",
    "Recession",
    "Scarab",
    "SO...ANGRY...",
    "Sputnik",
    "Streaking",
    "Swarm",
    "That's Just... Wrong",
    "They Come Back",
    "Thunderstorm",
]

_H3: list[str] = [
    "Acrophobia",
    "Anger",
    "Bandana",
    "Black Eye",
    "Blind",
    "Bonded Pair",
    "Boom",
    "Catch",
    "Cowbell",
    "Eye Patch",
    "Famine",
    "Fog",
    "Foreign",
    "Ghost",
    "Grunt Birthday Party",
    "Iron",
    "IWHBYD",
    "Jacked",
    "Malfunction",
    "Masterblaster",
    "Mythic",
    "Pinata",
    "Recession",
    "SO...ANGRY...",
    "Swarm",
    "That's Just... Wrong",
    "They Come Back",
    "Thunderstorm",
    "Tilt",
    "Tough Luck",
]

_ODST: list[str] = [
    "Acrophobia",
    "Anger",
    "Bandana",
    "Black Eye",
    "Blind",
    "Bonded Pair",
    "Boom",
    "Catch",
    "Cowbell",
    "Eye Patch",
    "Famine",
    "Foreign",
    "Ghost",
    "Grunt Birthday Party",
    "Iron",
    "IWHBYD",
    "Jacked",
    "Malfunction",
    "Masterblaster",
    "Mythic",
    "Pinata",
    "Recession",
    "SO...ANGRY...",
    "Swarm",
    "That's Just... Wrong",
    "Thunderstorm",
    "Tilt",
    "Tough Luck",
]

_H4: list[str] = [
    "Acrophobia",
    "Bandana",
    "Black Eye",
    "Blind",
    "Catch",
    "Cowbell",
    "Famine",
    "Fog",
    "Grunt Birthday Party",
    "Iron",
    "IWHBYD",
    "Mythic",
    "Thunderstorm",
    "Tilt",
    "Tough Luck",
]

# Halo: Reach (MCC careerdb <HaloReach><Skulls>, reach-skulls.md 1.1): no Acrophobia; Boots Off The Ground is never an item (QUESTIONS #28 b).
# The generated data/reach_skull_data.py holds the ids; tests/test_reach_skulls.py ties the two together.
_REACH: list[str] = [
    "Bandana",
    "Black Eye",
    "Blind",
    "Catch",
    "Cowbell",
    "Famine",
    "Fog",
    "Grunt Birthday Party",
    "Iron",
    "IWHBYD",
    "Mythic",
    "Thunderstorm",
    "Tilt",
    "Tough Luck",
]

GAME_SKULLS: dict[str, list[str]] = {
    "ce":    _CE,
    "h2a":   _H2A,
    "h3":    _H3,
    "odst":  _ODST,
    "h4":    _H4,
    "reach": _REACH,
}

_CENS: list[str] = [
    "Bandana",
    "Boom",
    "Ghost",
    "Grunt Birthday Party",
    "Grunt Funeral",
    "Malfunction",
    "Pinata",
    "Sputnik",
    "Acrophobia"
]

_H2ANS: list[str] = []

_H3NS: list[str] = []

_ODSTNS: list[str] = []

_H4NS: list[str] = []

_REACHNS: list[str] = ["Bandana", "Cowbell", "Grunt Birthday Party", "IWHBYD"]   # the 1.00x / 0.00x ones (NON_SCORING below)

NON_SCORING_SKULLS: dict[str, list[str]] = {
    "ce": _CENS,
    "h2a": _H2ANS,
    "h3": _H3NS,
    "odst": _ODSTNS,
    "h4": _H4NS,
    "reach": _REACHNS,
}

# 1.00x multiplier - placed in item pool but no score effect
NON_SCORING: frozenset[str] = frozenset({
    "Boom",
    "Cowbell",
    "Feather",
    "Ghost",
    "Grunt Birthday Party",
    "Grunt Funeral",
    "IWHBYD",
    "Malfunction",
    "Pinata",
    "Prophet Birthday Party",
    "SO...ANGRY...",
    "Sputnik",
    "Swarm",
    "They Come Back",
    "Acrophobia",
    "Bandana",
    "Bonded Pair",
    "Envy",
    "Scarab",
})

# Halo: Reach skull-run checks may hold progression / useful items only when True. They stay EXCLUDED (filler only) until the engine-bit table
# (data/reach/skulls.json, H until the observe session R1/R2) is confirmed by a playtest: a wrong bit makes a check unsendable, and an unsendable
# location must never hold another player's item (8.REACH.SK QA M1; same pattern as kill_ids.KILL_PROGRESSION_OK). Lift here after R1/R2.
REACH_SKULL_RUNS_OK = False

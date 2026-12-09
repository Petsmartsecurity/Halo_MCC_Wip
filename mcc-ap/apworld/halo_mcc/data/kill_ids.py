"""Kill-milestone and infection-form identity (ADR-001 Amendments A and B). Hand-written; stdlib only, so the repo tests can import it directly.

A milestone's identity is (mission, kill count k), so any interval maps onto the same IDs:
    id = 1_000_000_000 + game*10_000_000 + (100 + mission_no)*10_000 + k        k = 1..9999
Infection-form checks (Flood swarm deaths, Amendment B) have their own block, so they can never meet a milestone or species ID:
    id = 1_000_000_000 + game*10_000_000 + (200 + mission_no)*10_000 + k
The launcher (HaloAP_launcher/kill_tracker.h, MilestoneId / InfectionId) uses the same formulas; tests/test_kill_ids_agree.py
fails if either side drifts. game = digit of KILL_GAMES (CE 1; ADR-009), mission_no is 1..KILL_GAMES max in campaign order (CE: a10, a30, a50, b30, b40, c10, c20, c40, d20, d40).
"""
from typing import NamedTuple

KILL_BASE = 1_000_000_000
GAME_STRIDE = 10_000_000
GAME_CE, GAME_H2, GAME_H3, GAME_H4, GAME_ODST, GAME_REACH = 1, 2, 3, 4, 5, 6  # ADR-009; H4 digit reserved, never used
MAX_K = 9999
DATAPACKAGE_PERCENT = 90  # the largest kill_milestone_max_percent EVER offered (Amendment A); the data package may only grow
MAX_PERCENT = 80          # the largest kill_milestone_max_percent / infection cap offered now (PLAN 6.R)


class KillGame(NamedTuple):
    digit: int         # the game digit of the id formula
    max_mission: int   # mission_no runs 1..max_mission in campaign order (the block is (100|200 + mission_no))


# Games that have kill checks: code (games.py) -> identity. A new game is one row here plus its data in locations.KILL_DATA
# (ADR-009; mission ranges planned: H2 15, ODST 11, Reach 12). CE, H3 (8.H3.K) and Reach (8.REACH.K), the last two experimental, have data so far.
KILL_GAMES = {"CE": KillGame(GAME_CE, 10), "H3": KillGame(GAME_H3, 11), "REACH": KillGame(GAME_REACH, 12)}


def _check(kind: str, mission_no: int, k: int, game: int) -> None:
    top = next((g.max_mission for g in KILL_GAMES.values() if g.digit == game), None)
    if top is None:
        raise ValueError(f"{kind}: game {game} has no kill checks")
    if not (1 <= mission_no <= top and 1 <= k <= MAX_K):
        raise ValueError(f"{kind} out of range: game {game}, mission {mission_no}, k {k}")


def milestone_id(mission_no: int, k: int, game: int = GAME_CE) -> int:
    _check("milestone", mission_no, k, game)
    return KILL_BASE + game * GAME_STRIDE + (100 + mission_no) * 10_000 + k


def infection_id(mission_no: int, k: int, game: int = GAME_CE) -> int:
    _check("infection check", mission_no, k, game)
    return KILL_BASE + game * GAME_STRIDE + (200 + mission_no) * 10_000 + k


def infection_name(mission: str, k: int) -> str:
    return f"{mission} - {k} Infection Form" if k == 1 else f"{mission} - {k} Infection Forms"


def milestone_name(mission: str, k: int) -> str:
    return f"{mission} - {k} Kill" if k == 1 else f"{mission} - {k} Kills"


def milestone_cap(count: int, percent: int) -> int:
    """Highest milestone a seed may create: floor(count * percent / 100)."""
    return count * percent // 100


def datapackage_max_k(normal: int, legendary: int) -> int:
    """Highest k kept in the data package for a mission, whatever the options are. The spec's floor(legendary*90/100)
    is not enough on missions where Legendary has fewer enemies than Normal (a30, a50), so the larger count is used."""
    return milestone_cap(max(normal, legendary), DATAPACKAGE_PERCENT)


def milestone_ks(count: int, interval: int, percent: int):
    """The k values a seed creates: interval, 2*interval, ... <= floor(count * percent / 100). interval 0 = none."""
    if interval <= 0:
        return range(0)
    return range(interval, milestone_cap(count, percent) + 1, interval)


# Scan fallback (user 2026-11-28): a mission/difficulty with no measured complete run may take its basis from the static
# map scan (hostile enemies placed on that difficulty). Every complete run measured so far (CE Normal 10, CE Legendary 4,
# H2 Legendary 4; one run each) produced at least 59% of the scan (The Maw Normal 185/312), Flood missions far more
# (The Library Legendary 197%). Basis = 70% of the scan, so the highest milestone (MAX_PERCENT 80 of it) asks for 56% of
# the scan and progression (at most 50 of it) for 35%: below every measured run.
SCAN_BASIS_PERCENT = 70


def scan_basis(placed: int) -> int:
    """Basis taken from the map scan alone: floor(placed * SCAN_BASIS_PERCENT / 100)."""
    return placed * SCAN_BASIS_PERCENT // 100


def basis_for(difficulty: str, normal_map: int, legendary_map: int, measured: int, legendary_measured: int = 0) -> int:
    """Enemy count the milestone cap is taken from, for one mission (PLAN 6.R). `measured` = counted kills in one complete
    Normal run (data/h1/kill_basis.json). normal: that. heroic: that too (no Heroic telemetry yet; Heroic spawns between
    Normal and Legendary, so the Normal figure is reachable). legendary: the measured complete Legendary run
    (`legendary_measured`, kill_basis.json by_difficulty; user 2026-11-28) where one exists; otherwise the larger of the
    Normal figure (scaled down by Legendary/Normal map count where Legendary has FEWER enemies, a30 / a50; never scaled up)
    and the scan fallback scan_basis(legendary_map) (user 2026-11-28)."""
    if difficulty == "legendary":
        if legendary_measured > 0:
            return legendary_measured
        proxy = measured * legendary_map // normal_map if legendary_map < normal_map else measured
        return max(proxy, scan_basis(legendary_map))
    return measured


def datapackage_milestone_max_k(normal_map: int, legendary_map: int, measured: int, legendary_measured: int = 0) -> int:
    """Highest k kept in the data package: everything Amendment A already published, plus MAX_PERCENT of the measured basis
    (the larger of the Normal and the measured Legendary run). The data package only grows."""
    return max(datapackage_max_k(normal_map, legendary_map),
               milestone_cap(max(measured, legendary_measured, scan_basis(legendary_map)), MAX_PERCENT))


def infection_ks(swarm_basis: int, interval: int):
    """k values a seed creates: interval, 2*interval, ... <= floor(swarm_basis * 80 / 100). Missions with no swarm data: none."""
    if interval <= 0 or swarm_basis <= 0:
        return range(0)
    return range(interval, milestone_cap(swarm_basis, MAX_PERCENT) + 1, interval)


# 80% of min(lowest static per-squad enemy count over all difficulties, measured complete Normal run), per mission:
# the most a milestone may ask for before it can hold NO progression whatever the player does
# (docs/research/h1-per-enemy-checks.md section 5; hand-frozen from that table, a test checks 50% of the basis stays below it).
# CE only. A game with no entry here (H3: no measured run, no per-squad difficulty counts; ADR-010) is capped by its own basis alone:
# locations.py takes PROGRESSION_SAFE_CAP.get(mission, basis) - the basis is already 70% of the map scan, so progression (<= 50% of it) asks for <= 35% of the scan.
# Games whose kill milestones may hold progression. Every other game's milestones are EXCLUDED (filler only) until its first kill playtest
# passes (8.H3.K QA M1/m2: an unplaytested DLL hostility rule that counts nothing must never lock other players' items). Lift per game here.
KILL_PROGRESSION_OK = {"CE"}
PROGRESSION_SAFE_CAP = {
    "The Pillar of Autumn": 100, "Halo (CE)": 109, "The Truth and Reconciliation": 244, "The Silent Cartographer": 115,
    "Assault on the Control Room": 307, "343 Guilty Spark": 135, "The Library": 248, "Two Betrayals": 303,
    "Keyes": 251, "The Maw": 148,
}

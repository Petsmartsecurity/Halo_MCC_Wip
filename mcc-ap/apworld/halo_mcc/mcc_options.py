from dataclasses import dataclass
import os

from Options import PerGameCommonOptions, Toggle, Choice, Range, Visibility, DeathLink

# Halo 2 is observe-only on the DLL side (ADR-004 decision 5): it cannot be selected in a release seed. Generation fails
# with an OptionError unless HALOAP_EXPERIMENTAL=1 (checked in generate_early.py); the options are hidden from the template.
EXPERIMENTAL_ENV = "HALOAP_EXPERIMENTAL"
_H2_VISIBILITY = Visibility.all if os.environ.get(EXPERIMENTAL_ENV) == "1" else Visibility.spoiler


class SkullSanity(Choice):
    """
    Adds skull disabler items to the item pool. All included skulls are forced
    on at game start; receiving a "Disable X" item lets you toggle that skull off.

    off:         No skull items or logic.
    non_scoring: non scoring skulls are locked off, reciving the item for them lets you turn them on.
    all: All skulls are locked, scoring skulls are locked on and non scoring skulls are locked off. reciving the item for them lets you toggle them.
    inverted: all skulls are locked off, reciving the item for them lets you turn them on.
    """
    display_name = "Skull Sanity"
    option_off = 0
    option_non_scoring = 1
    option_all = 2
    option_inverted = 3
    default = 1


class KillMilestoneInterval(Range):
    """
    Adds a check every N enemy kills in each mission (N, 2N, 3N, ...), so with 25 you get checks at 25, 50, 75
    kills and so on. The count restarts each time you start a mission, and a check is sent the moment the kill
    happens (reverting to a checkpoint does not take it back). Kills by allies and vehicles count; enemies that
    a script removes count too; Flood infection forms do not (see kill_infection_interval).

    0 turns kill milestone checks off. 1 is a check for every single kill up to the cap, which is hundreds per
    mission, so choose small numbers with care: many more locations, and a bigger multiworld. The highest milestone
    in a mission is set by kill_milestone_max_percent, kill_difficulty and the measured enemy count of that mission.
    """
    display_name = "Kill Milestone Interval"
    range_start = 0
    range_end = 100
    default = 0


class KillMilestoneMaxPercent(Range):
    """
    The highest kill milestone in a mission is at most this percent of the number of counted kills a normal
    playthrough of that mission really produces (measured in real runs on Normal, not the number of enemies placed
    on the map, which is larger because many only spawn in some routes), so every milestone can be reached in one
    run. For example 80 on a mission where a run counts 133 kills gives milestones up to 106 kills. Never more
    than 80. Only used when kill_milestone_interval is above 0.
    """
    display_name = "Kill Milestone Max Percent"
    range_start = 10
    range_end = 80
    default = 80


class KillMilestoneProgressionPercent(Range):
    """
    Milestones above this percent of the mission's measured kill count are still checks, but they are EXCLUDED
    from holding progression items: only filler (and other non-progression items) can be placed there. The kill
    count restarts every time a mission is started, and the measured count is ONE complete run by one player on
    Normal; a player who skips sections, rushes, or plays Heroic or Legendary can end a run well below it, and a
    progression item behind a milestone nobody can reach would block the whole multiworld. So this cannot go above
    50, and a milestone is also never progression above 80 percent of the smaller of the measured count and the
    lowest static enemy count of any difficulty (docs/research/h1-per-enemy-checks.md, section 5).
    Only used when kill_milestone_interval is above 0.
    """
    display_name = "Kill Milestone Progression Percent"
    range_start = 10
    range_end = 50
    default = 50


class KillDifficulty(Choice):
    """
    Which difficulty the milestone cap is calibrated for. Normal is measured (one complete playthrough of each
    mission); Legendary is measured for Halo (CE), 343 Guilty Spark, The Library and Keyes (one complete run each, many
    more kills than Normal in the Flood missions) and provisional elsewhere; Heroic is provisional. Milestones above
    kill_milestone_progression_percent never hold progression whatever you choose.

    normal:    The measured Normal count of each mission. Other difficulties spawn a similar number of enemies, but
               a few squads are smaller on Legendary, so a Legendary player may end a run below it.
    heroic:    Provisional: the same measured Normal count.
    legendary: The measured Legendary count where one exists (Halo 158, 343 Guilty Spark 235, The Library 871,
               Keyes 543). Elsewhere provisional: the larger of the measured Normal count (scaled down by Legendary /
               Normal enemies placed in the two missions where Legendary has fewer, Halo CE and The Truth and
               Reconciliation) and 70 percent of the hostile enemies placed on Legendary (every run measured so far
               produced at least 59 percent of what is placed).
    """
    display_name = "Kill Difficulty"
    option_normal = 0
    option_legendary = 1
    option_heroic = 2
    default = 0


class KillInfectionInterval(Range):
    """
    Adds a check every N Flood infection forms killed in a mission (N, 2N, 3N, ...). Infection forms are the small
    Flood swarm that bursts out of pods and carriers; they are not counted by kill_milestone_interval. A mission only
    has these checks when real playthroughs recorded its infection forms (today: The Library, Two Betrayals, Keyes,
    The Maw; not 343 Guilty Spark). The highest check is at most 80 percent of the infection forms one run produced,
    and the numbers vary a lot with play style, so these checks never hold progression items (filler only).

    0 turns infection form checks off.
    """
    display_name = "Kill Infection Interval"
    range_start = 0
    range_end = 100
    default = 0


class KillSpeciesChecks(Toggle):
    """
    Adds a "First <enemy type> Kill" check in each mission for every enemy type that appears there in numbers
    (for example grunt, elite, jackal). Independent of the kill milestones.
    """
    display_name = "Kill Species Checks"
    default = False


class SkullsRequired(Range):
    """
    How many scoring skulls need to be disabled before mission completion is in logic
    only affects all option for skullsanity
    """
    display_name = "Required Skull Disables"
    range_start = 0
    range_end = 14
    default = 8


# class Powerups(Toggle):
#    """Should Powerups be locations"""
#    display_name = "Enable Powerups"
#    default = True

class CeEnabled(Toggle):
    """Should CeEnabled be locations"""
    display_name = "Enable Halo CE"
    default = True


class CeFinalMission(Choice):
    """What the goal mission for halo CE is"""
    display_name = "Final CE Mission"
    default = 10
    option_pillar_of_autumn = 1
    option_halo = 2
    option_truth_and_reconciliation = 3
    option_silent_cartographer = 4
    option_assault_on_the_control_room = 5
    option_343_guilty_spark = 6
    option_library = 7
    option_two_betrayals = 8
    option_keyes = 9
    option_the_maw = 10
    option_random_choice = 11


class H2Enabled(Toggle):
    """EXPERIMENTAL, not available in release seeds: Halo 2 support only observes in the game for now, so generation
    refuses this option unless the environment variable HALOAP_EXPERIMENTAL=1 is set."""
    display_name = "Enable Halo 2"
    visibility = _H2_VISIBILITY
    default = False


class H2FinalMission(Choice):
    """EXPERIMENTAL (see h2_enabled). What the goal mission for Halo 2 is. The Heretic is a cutscene and is never a mission."""
    display_name = "Final Halo 2 Mission"
    visibility = _H2_VISIBILITY
    default = 15
    option_the_armory = 2
    option_cairo_station = 3
    option_outskirts = 4
    option_metropolis = 5
    option_the_arbiter = 6
    option_the_oracle = 7
    option_delta_halo = 8
    option_regret = 9
    option_sacred_icon = 10
    option_quarantine_zone = 11
    option_gravemind = 12
    option_uprising = 13
    option_high_charity = 14
    option_the_great_journey = 15
    option_random_choice = 16


class H2SkullSanity(Choice):
    """
    EXPERIMENTAL (see h2_enabled). Halo 2 skull items, mirroring skullsanity (Halo CE). Halo 2 skulls are separate items
    ("<Skull> Skull (Halo 2)"): receiving one lifts the lock on that skull in Halo 2.

    off:         No Halo 2 skull items or logic.
    non_scoring: non scoring skulls are locked off, receiving the item for them lets you turn them on.
    all:         All skulls are locked, scoring skulls are locked on and non scoring skulls are locked off. receiving the item for them lets you toggle them.
    inverted:    all skulls are locked off, receiving the item for them lets you turn them on.

    The game side does not force or lock Halo 2 skulls yet (observe-only build); this only shapes the item pool and logic.
    """
    display_name = "Halo 2 Skull Sanity"
    visibility = _H2_VISIBILITY
    option_off = 0
    option_non_scoring = 1
    option_all = 2
    option_inverted = 3
    default = 0


class H2LegendarySkulls(Toggle):
    """
    EXPERIMENTAL (see h2_enabled). Seven of the 15 hidden Halo 2 skulls only appear on Legendary (That's Just... Wrong,
    Thunderstorm, IWHBYD, Catch, Ghost, Iron, Black Eye). Off: their checks do not exist, so a seed never needs Legendary.
    On: they are checks like the other eight; only turn it on if you play those missions on Legendary.
    """
    display_name = "Halo 2 Legendary-only Skull Checks"
    visibility = _H2_VISIBILITY
    default = False


class H2SkullsRequired(Range):
    """
    EXPERIMENTAL (see h2_enabled). With h2_skullsanity all: how many scoring Halo 2 skull items are needed before a Halo 2
    mission's completion is in logic (like skulls_required for Halo CE).
    """
    display_name = "Required Halo 2 Skull Items"
    visibility = _H2_VISIBILITY
    range_start = 0
    range_end = 17
    default = 8


class H3Enabled(Toggle):
    """EXPERIMENTAL, not available in release seeds: Halo 3 has mission locking, completion and chapter checks, but its final-mission goal is not playtested yet, so
    generation refuses this option unless the environment variable HALOAP_EXPERIMENTAL=1 is set."""
    display_name = "Enable Halo 3"
    visibility = _H2_VISIBILITY
    default = False


class H3FinalMission(Choice):
    """EXPERIMENTAL (see h3_enabled). What the goal mission for Halo 3 is. Arrival and Epilogue are cutscenes and are never missions.
    The values are the missions' MCC numbers (2..10), so random_choice is 12, not 11: 11 would be the Epilogue (QA 8.H3.B0 m4)."""
    display_name = "Final Halo 3 Mission"
    visibility = _H2_VISIBILITY
    default = 10
    option_sierra_117 = 2
    option_crows_nest = 3
    option_tsavo_highway = 4
    option_the_storm = 5
    option_floodgate = 6
    option_the_ark = 7
    option_the_covenant = 8
    option_cortana = 9
    option_halo = 10
    option_random_choice = 12


class OdstEnabled(Toggle):
    """EXPERIMENTAL, not available in release seeds: Halo 3: ODST has mission locking, mission completion checks, optional beacon checks and
    DeathLink in the game (launcher 1.2.18 or newer, required by the seed), but it is not playtested yet and has no chapter, audio-log, kill or effect checks,
    so generation refuses this option unless the environment variable HALOAP_EXPERIMENTAL=1 is set."""
    display_name = "Enable Halo 3: ODST"
    visibility = _H2_VISIBILITY
    default = False


class OdstFinalMission(Choice):
    """EXPERIMENTAL (see odst_enabled). What the goal mission for ODST is. Prepare to Drop and the Epilogue are cutscenes and are never missions.
    The values are the missions' MCC numbers (2..10), so random_choice is 12. Mombasa Streets is the hub: it has no Complete check (QUESTIONS #19),
    its only checks are the beacons and audio logs, which need the Access items of their flashbacks.
    As the final mission the goal is the hub exit, so victory needs all six flashback Access items (and every other ODST Access item)."""
    display_name = "Final ODST Mission"
    visibility = _H2_VISIBILITY
    default = 10
    option_mombasa_streets = 2
    option_tayari_plaza = 3
    option_uplift_reserve = 4
    option_kizingo_boulevard = 5
    option_oni_alpha_site = 6
    option_nmpd_hq = 7
    option_kikowani_station = 8
    option_data_hive = 9
    option_coastal_highway = 10
    option_random_choice = 12


class ReachEnabled(Toggle):
    """EXPERIMENTAL, not available in release seeds: Halo: Reach has mission locking, mission and chapter checks, skull items, skull-run checks and DeathLink in the
    game (launcher 1.2.15 or newer, 1.2.16 with skull items or skull-run checks), but it is not playtested yet and has no kill or effect checks, so generation refuses this option unless the environment variable HALOAP_EXPERIMENTAL=1 is set."""
    display_name = "Enable Halo: Reach"
    visibility = _H2_VISIBILITY
    default = False


class ReachFinalMission(Choice):
    """EXPERIMENTAL (see reach_enabled). What the goal mission for Halo: Reach is. Noble Actual and Credits are cutscenes and Lone Wolf is
    always open with no checks (QUESTIONS #22), so none of them is a mission here. The values are the missions' MCC numbers (2..10),
    so random_choice is 13 and picks one of the nine story missions."""
    display_name = "Final Reach Mission"
    visibility = _H2_VISIBILITY
    default = 10
    option_winter_contingency = 2
    option_oni_sword_base = 3
    option_nightfall = 4
    option_tip_of_the_spear = 5
    option_long_night_of_solace = 6
    option_exodus = 7
    option_new_alexandria = 8
    option_the_package = 9
    option_the_pillar_of_autumn = 10
    option_random_choice = 13


class ReachSkullSanity(Choice):
    """
    EXPERIMENTAL (see reach_enabled). Halo: Reach skull items, mirroring skullsanity (Halo CE): 14 items "<Skull> Skull (Halo Reach)" (Boots Off The
    Ground is never an item). Receiving one lifts the lock on that skull in Halo: Reach. Reach has no hidden skulls to find, so there are no pickup
    checks; the skulls pay off through reach_skull_run_checks.

    off:         No Halo: Reach skull items or lock.
    non_scoring: the four non scoring skulls (Bandana, Cowbell, Grunt Birthday Party, IWHBYD) are locked off until their item arrives.
    all:         scoring skulls are locked on, non scoring skulls are locked off; an item lifts that skull's lock (you may then toggle it in the MCC menu).
    inverted:    all 14 skulls are locked off until their item arrives.

    The lock writes the skull set of each Reach mission start (launcher setting reach_skull_force=0 in haloap_config.txt turns the writing off
    if the skull bit table of the first release proves wrong; the file is read when the launcher starts, so restart the launcher after editing it).
    """
    display_name = "Halo: Reach Skull Sanity"
    visibility = _H2_VISIBILITY
    option_off = 0
    option_non_scoring = 1
    option_all = 2
    option_inverted = 3
    default = 0


class ReachSkullsRequired(Range):
    """
    EXPERIMENTAL (see reach_enabled). With reach_skullsanity all: how many scoring Halo: Reach skull items are needed before a Reach mission's
    completion is in logic (like skulls_required for Halo CE). There are ten scoring skulls.
    """
    display_name = "Required Halo: Reach Skull Items"
    visibility = _H2_VISIBILITY
    range_start = 0
    range_end = 10
    default = 5


class ReachSkullRunChecks(Choice):
    """
    EXPERIMENTAL (see reach_enabled). Skull-run checks: finish a Reach mission with a given skull switched on from the start (it must still be on at
    the win). Reach has no skull pickups, so these are the skull locations.

    off:                 no skull-run checks.
    any_mission:         14 checks, one per skull: the first time that skull is on in any won pool mission.
    per_mission_scoring: 90 checks: each of the ten scoring skulls in each of the nine pool missions.
    per_mission_all:     126 checks: each of the 14 skulls in each of the nine pool missions.

    A skull's check needs that skull's item when reach_skullsanity locks the skull off (non_scoring: the four non scoring; inverted: all).
    Lone Wolf, Credits and Noble Actual never count.
    Until a playtest confirms the skull table these locations are excluded: they hold filler only, never another player's progression item.
    """
    display_name = "Halo: Reach Skull-Run Checks"
    visibility = _H2_VISIBILITY
    option_off = 0
    option_any_mission = 1
    option_per_mission_scoring = 2
    option_per_mission_all = 3
    default = 1


class OdstBeaconChecks(Toggle):
    """EXPERIMENTAL (see odst_enabled). Adds one check per Mombasa Streets beacon (6). A beacon check needs that flashback's Access item."""
    display_name = "ODST Beacon Checks"
    visibility = _H2_VISIBILITY
    default = False


class OdstAudioLogChecks(Toggle):
    """EXPERIMENTAL (see odst_enabled). Adds one check per audio log (30: 29 in Mombasa Streets, 1 in Data Hive). A Mombasa Streets log
    needs the Access item of the flashback it belongs to."""
    display_name = "ODST Audio Log Checks"
    visibility = _H2_VISIBILITY
    default = False


class EffectItems(Toggle):
    """
    EXPERIMENTAL. Replaces the plain "filler" items with effect items that act on the running game when received:
    helpful ones (Medkit, Overshield, 30 s Active Camo, Ammo Refill, Grenade Pack, Magnum / Shotgun / Sniper Rifle / Rocket Launcher
    drops that land on the ground next to you with full ammo, 20 s Invulnerable, 30 s Infinite Ammo, 30 s Moon Gravity) and the
    trap Shields Down (your shield drops to zero and does not recharge for 5 seconds; health is untouched). A weapon drop gives a
    similar weapon on a map that lacks the wanted one (no sniper rifle in that map: a rocket launcher, shotgun, ...). Traps are not
    meant to kill you, but you are weaker for a moment. Only filler is replaced,
    so no check, mission or skull item changes. Works in Halo CE, Halo 2 and (experimental) Halo: Reach campaign missions; with several games on,
    only the effects EVERY enabled game can do are used and the rest are left out of the seed: with Halo: Reach on that is Medkit, Invulnerable,
    Moon Gravity, Shields Down and the six timed skulls (Infinite Ammo, Grunt Birthday Party, Famine, Black Eye, Catch, Blind), so Halo CE's weapon drops, Overshield,
    Active Camo, Grenade Pack and Ammo Refill do not appear in a seed that includes Reach. An item waits until you are in a game that can apply
    it. Halo: Reach notes: Medkit, Invulnerable, Moon Gravity and Shields Down act on player 1 only, nothing happens in Reach co-op (the item is used up),
    Moon Gravity is held in Long Night of Solace (its script sets gravity), a timed skull you already have switched on (menu or skull items) is left alone, and nothing is applied in Firefight or the menus. Halo 2 notes: Invulnerable blocks ALL damage (stronger than CE) and a mission script that toggles protection itself can end it
    early; Moon Gravity is held in Cairo Station and The Oracle (their scripts set gravity); Medkit and Shields
    Down act on player 1 only; every effect is held in Halo 2 co-op. After a checkpoint revert or a Resume the effects' undo is posted again once (this can end a
    protection a mission script set itself); if MCC is restarted with a save taken during an effect, the effect can stay on. observe_logging=0
    also disables Halo 2 effects.

    An effect waits until you are in a mission, alive, on foot (drops, ammo) and out of cutscenes, and is applied at most one per
    10 seconds; effects do not survive a checkpoint revert; they are never repeated when you reconnect. Off by default: not yet
    tested in a long play session.
    """
    display_name = "Effect Items"
    default = False


class TrapPercentage(Range):
    """
    With effect_items on: the chance (in percent) that a replaced filler item is a trap instead of a helpful effect.
    0 = no traps, 100 = only traps. Ignored when effect_items is off.
    """
    display_name = "Trap Percentage"
    range_start = 0
    range_end = 100
    default = 20


class DeathLinkAmnesty(Range):
    """
    DeathLink amnesty: how many of your own deaths it takes to send ONE DeathLink to the multiworld. 1 = every death sends
    (the plain behaviour). 3 = your deaths 1 and 2 send nothing, your 3rd death sends a DeathLink and the count starts again
    from zero. You still receive every DeathLink sent by others. Only used with death_link on. The count is kept by your
    launcher (needs launcher 1.2.12 or newer when this is above 1).
    """
    display_name = "DeathLink Amnesty"
    range_start = 1
    range_end = 20
    default = 1


class GoalMode(Choice):
    """
    How the run is won when more than one Halo game is enabled (for example Halo CE and Halo 2). With a single game
    enabled both choices are identical: beating that game's final mission wins the run.

    per_game:  every enabled game has its own final mission (ce_final_mission, h2_final_mission). Beating a game's final
               mission finishes THAT game. If the host allows !release at any time (release "enabled" or
               "auto-enabled"), all of that game's checks you have not found yet are sent out to the multiworld at once;
               with the host's default ("auto"), "goal" or "disabled" they stay open to collect. The run is won when every
               enabled game is finished.
    one_final: all games' checks and missions are pooled and ONE final mission, drawn at random from the enabled games'
               final missions, is the only goal. The other games' final missions become ordinary missions (unlocked
               by their Access item, with their normal checks) and beating them does not count towards the goal.
    """
    display_name = "Goal Mode"
    visibility = _H2_VISIBILITY  # only matters with more than one game; shown together with the Halo 2 options
    option_per_game = 0
    option_one_final = 1
    default = 0


@dataclass
class MCCOptions(PerGameCommonOptions):
    skullsanity: SkullSanity
    kill_milestone_interval: KillMilestoneInterval
    kill_milestone_max_percent: KillMilestoneMaxPercent
    kill_milestone_progression_percent: KillMilestoneProgressionPercent
    kill_difficulty: KillDifficulty
    kill_species_checks: KillSpeciesChecks
    kill_infection_interval: KillInfectionInterval
    skulls_required: SkullsRequired
    # powerups: Powerups
    ce_enabled: CeEnabled
    ce_final_mission: CeFinalMission
    h2_enabled: H2Enabled
    h2_final_mission: H2FinalMission
    h2_skullsanity: H2SkullSanity
    h2_legendary_skulls: H2LegendarySkulls
    h2_skulls_required: H2SkullsRequired
    h3_enabled: H3Enabled
    h3_final_mission: H3FinalMission
    odst_enabled: OdstEnabled
    odst_final_mission: OdstFinalMission
    odst_beacon_checks: OdstBeaconChecks
    odst_audio_log_checks: OdstAudioLogChecks
    goal_mode: GoalMode
    effect_items: EffectItems
    trap_percentage: TrapPercentage
    # Halo: Reach (8.REACH.A): after every older game option (before death_link), so no older option's roll changes (QA m2)
    reach_enabled: ReachEnabled
    reach_final_mission: ReachFinalMission
    reach_skullsanity: ReachSkullSanity
    reach_skulls_required: ReachSkullsRequired
    reach_skull_run_checks: ReachSkullRunChecks
    # AP's standard toggle (ADR-008): every supported game (CE, Halo 2, Halo 3, ODST, Reach), not in co-op. Needs a launcher >= 1.2.11, and >= 1.2.13
    # when Halo 2 / Halo 3 / ODST is enabled (the world requires it of the client; Reach joins the rule when it gets an enabled option)
    death_link: DeathLink
    death_link_amnesty: DeathLinkAmnesty

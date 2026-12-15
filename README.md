# Kinetic Override

An OAR-style animation replacer for Cyberpunk 2077.

The goal is the Cyberpunk equivalent of Skyrim's Open Animation Replacer: animation
authors ship a pack, players drop it in, and the pack's animations replace the game's
own when conditions are met (who the character is, what they hold, where they are),
without anyone editing game files or overwriting each other.

**Status: working prototype for NPCs, not a release yet.** A pack made of two text
files and an archive adds an animation set to chosen characters and plays it only while
its conditions hold. Tested in game on 2.51. V (the player) is not supported yet.

## How a pack works (Milestone 2, December 2026)

A pack ships no edited game files and no code:

1. **Archive** with the author's `.anims` sets at their own paths.
2. **ArchiveXL `.xl` file** that adds each set to the target entities, gated by a named
   switch. Use a priority below 128 so it wins over the game's own sets.

   ```yaml
   animations:
     - entity:
         - base\characters\entities\citizen\citizen__lowlife_wa.ent
         - ep1\characters\entities\citizen\citizen__ep1_lowlife_wa.ent
       set: my_pack\anims\lowlife_walk.anims
       priority: 60
       vars: [MyPack_Walk]
   ```

3. **TweakXL `.yaml` file** in `r6\tweaks` that says when each switch is on.

   ```yaml
   KineticOverride.rules:
     $type: array:String
     $value:
       - !append-once MyPack.Walk

   MyPack.Walk.switch: n"MyPack_Walk"
   MyPack.Walk.when: [ "time 20-6", "not combat" ]
   ```

All conditions of a rule must hold. Rules that share a switch are alternatives: the
switch is on when any of them holds. The script in `mod\r6\scripts` reads the rules,
checks them twice a second per NPC and flips the switch when the result changes.

| Condition | Meaning | Tested in game |
| --- | --- | --- |
| `distance < N`, `distance > N` | Metres between the character and V | Yes |
| `time H-H` | Game hours, may wrap past midnight (`20-6`) | Yes |
| `combat`, `alerted` | The character's own state | No |
| `health < N`, `health > N` | The character's health in percent | No |
| `rain` | It is raining | No |
| `crowd` | The character is an ambient crowd NPC | No |
| `player_combat` | V is in combat | No |
| `chance N` | A fixed N percent of characters | No |
| `not ...` | Inverts any condition above | No |

A working sample pack is in `probes\archivexl` (`KineticOverrideProbe.xl` and `.yaml`).

Requirements: RED4ext, ArchiveXL, TweakXL, redscript. Tested with RED4ext 1.32.0,
ArchiveXL 1.29.0, TweakXL 1.13.0, Codeware 1.22.0 and redscript 0.5.32 installed.

## What is proven (Milestone 1, December 2026)

| Question | Answer |
| --- | --- |
| Can a mod add an animation set on top of a character's own? | Yes. A new entry on the entity's `root` animated component overrides clips of the same name. |
| Which priority wins? | The lower number. An entry at 78 beats the game's 128 and 200. An entry at 250 does nothing. |
| Can a set be switched per character at runtime? | Yes. An entry tied to a named switch stays off until a script calls `AnimationControllerComponent.SetAnimWrapperWeight(character, name, 1.0)`. |
| Does it reach street crowds? | Yes, but with Phantom Liberty installed crowds spawn from the DLC copies under `ep1\characters\entities\citizen\`, not the base copies. |

Things that cost time, so nobody repeats them:

- NPC entity files are flattened copies. `woman_base.ent` is not read through them.
- With Phantom Liberty there are two copies of most character entities. Edit the `ep1` one.
  V's entity (`player_wa_fpp.ent`) also has a newer copy in the DLC archive.
- Component strings inside `.ent` files are compressed, so a raw byte search only sees
  root-level strings such as appearance names.
- Street NPCs are a poor test target. Spawn one by path instead (the CET probe has buttons).

## Still to do

- V (the player), using the same rules.
- Test the conditions marked "No" above, and add more (held weapon, stance, location).
- Rules for which clips a set must contain and how sets blend.
- Target groups, so a pack does not have to list every entity file by hand.

## Repository layout

| Path | What it is |
| --- | --- |
| `mod\r6\scripts\KineticOverride\` | The condition engine (redscript). |
| `probes\archivexl\` | Sample pack: `.xl` (sets and switches) and `.yaml` (rules). |
| `src\*.py` | Helpers that inspect and patch `.ent` JSON and edit `.anims.glb` clips for visible test poses. |
| `src\build_*.ps1` | Build scripts for each probe version. They are a record of the experiments, not a product. |
| `src\wkhost\` | Small C# host around WolvenKit's libraries that imports edited `.anims.glb` files. |
| `probes\cet\oar_probe\` | Cyber Engine Tweaks script: spawn test NPCs, flip switches, log which sets the game loaded. |

The scripts contain absolute paths from the machine they were written on. Adjust `$root`
and `$game` at the top of each script before running.

## Requirements for the probes

- Cyberpunk 2077 (tested on 2.51 with Phantom Liberty)
- Cyber Engine Tweaks
- WolvenKit CLI 9.x and Python 3

## Game files

This repository contains no game assets and none should be committed. Everything
extracted from or built out of the game's files stays in ignored folders.

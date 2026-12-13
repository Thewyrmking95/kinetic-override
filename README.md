# Kinetic Override

An OAR-style animation replacer for Cyberpunk 2077.

The goal is the Cyberpunk equivalent of Skyrim's Open Animation Replacer: animation
authors ship a pack, players drop it in, and the pack's animations replace the game's
own when conditions are met (who the character is, what they hold, where they are),
without anyone editing game files or overwriting each other.

**Status: early research. There is no playable mod yet.** This repository currently
holds the probe tooling that proved the core mechanism in game (2.51).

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

## Planned design

1. **Pack format.** An archive with the author's `.anims` files plus a small manifest that
   names the target characters, a priority and the conditions.
2. **Condition engine.** Script side. Evaluates conditions per character and flips that
   pack's switch on or off.
3. **Applier.** Registers each pack's set on the target entities (through ArchiveXL once it
   runs on the current game version), so no pack ships edited game files.

## Repository layout

| Path | What it is |
| --- | --- |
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

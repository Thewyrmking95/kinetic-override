# Kinetic Override

An OAR-style animation replacer for Cyberpunk 2077.

The goal is the Cyberpunk equivalent of Skyrim's Open Animation Replacer: animation
authors ship a pack, players drop it in, and the pack's animations replace the game's
own when conditions are met (who the character is, what they hold, where they are),
without anyone editing game files or overwriting each other.

**Status: working prototype for NPCs and V, not a release yet.** A pack made of two text
files and an archive adds an animation set to chosen characters and plays it only while
its conditions hold. Tested in game on 2.51 with NPCs and with a female V.

## Installing

Kinetic Override itself is two small files, and does nothing until a pack is installed:

```
r6\scripts\KineticOverride\KineticOverride.reds   the condition engine
r6\tweaks\KineticOverride\KineticOverride.yaml    settings
```

Copy the `r6` folder from `mod\` (or from the release zip) into the game folder, or
install it as one mod in a mod manager. It needs RED4ext, ArchiveXL, TweakXL and
redscript. A pack is a separate mod that needs Kinetic Override.

`src\build_release.ps1` writes three zips, none of which contains animation or game files:

| Zip | For | Contents |
| --- | --- | --- |
| `KineticOverride-<version>.zip` | Players | The two files above. |
| `KineticOverride-ExamplePack-NightCityMoods-<version>.zip` | Players | A test / example pack, not a finished animation mod, ready to install: `archive\pc\mod\NightCityMoods.xl` and `r6\tweaks\KineticOverride\NightCityMoods.yaml`. |
| `KineticOverride-PackTool-<version>.zip` | Pack authors | The group tool and the example pack sources. |

Tested in December 2026 with the engine and the pack installed as two separate mods in
Mod Organizer 2, straight from the zips.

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
checks them twice a second per character and flips the switch when the result changes.

A rule applies to NPCs unless it says otherwise. Add `target` to make it apply to V only:

```yaml
MyPack.VWalk.switch: n"MyPack_VWalk"
MyPack.VWalk.target: n"player"
MyPack.VWalk.when: [ "time 20-6" ]
```

| Condition | Meaning | Tested in game |
| --- | --- | --- |
| `distance < N`, `distance > N` | Metres between the character and V | Yes |
| `time H-H` | Game hours, may wrap past midnight (`20-6`) | Yes |
| `combat`, `alerted` | The character's own state. In a rule for V, `combat` means V is in combat. | Detection only |
| `health < N`, `health > N` | The character's health in percent | Yes |
| `rain` | It is raining | Yes |
| `crowd` | The character is a civilian: true for street crowds and for citizens spawned by path, false for gang members and police | Detection only |
| `player_combat` | V is in combat | Detection only |
| `chance N` | A fixed N percent of characters. Each character rolls once per rule when it appears. | Yes |
| `crouching` | V is crouching | Yes |
| `sprinting` | V is sprinting | Detection only |
| `weapon` | V holds any weapon. Raised fists count. In a rule for NPCs the three weapon words read the NPC's own drawn weapon instead (a holstered one does not count); that NPC side is not yet tested in game. | Yes (V) |
| `melee`, `ranged` | V holds a melee or a ranged weapon. Fists are melee. | Detection only |
| `weapon <type>` | V holds that weapon type, named as the game does without the prefix. Seen in game: `fists`, `handgun`, `revolver`, `rifle` (assault rifles), `precisionrifle`, `shotgun`, `shotgundual`, `submachinegun`, `sniperrifle`, `katana`, `knife`, `machete`, `onehandedclub`, `twohandedclub`. | Yes (`fists`) |
| `vehicle` | V is in a vehicle | Detection only |
| `swimming` | V is in water | No |
| `not ...` | Inverts any condition above | Yes |

"Yes" means a rule using the condition visibly switched a set in game. "Detection only"
means the engine's debug readout showed the right value in game, but no rule has been
driven by it yet.

A working sample pack is in `examples\sample-pack` (`KineticOverrideProbe.xl.src` and
`.yaml`). Its animation sets are test poses built from game files, so they are not in
the repository; `src\build_xl_probe.ps1` rebuilds them.

Interactions keep working: an NPC using a vending machine played the machine's own
animation over a pack's walk and idle set (seen in game once, not tested further).

### When two rules hold on the same character

By default both switches go on and the set with the lower `priority` number in the `.xl`
file wins. That priority is fixed when the character loads. To decide the winner in the
rules instead, give the rules a rank:

```yaml
MyPack.Rain.rank: 2
MyPack.Drunk.rank: 1
```

Higher rank wins, and 0 is the default and the lowest. Of the rules that hold on one
character, only those with the highest rank keep their switch on, so here a drunk man
in the rain walks the rain walk. Rules of equal rank all stay on, and the `.xl` priority
decides between their sets as before.

Rank compares every rule that holds on the character, including rules from other packs
and rules about unrelated animations. Leave it at 0 unless your rules fight over the
same clips, and give rules that should run side by side the same rank.

### Locked attacks

During a melee attack the game's AI slides an NPC towards the target, up to about 2 m at
3 m/s or more, and turns the NPC, on top of the clip's own root motion. Clips made for
locked attacks (Skyrim's MCO packs, Souls-like movesets) then skate on their feet. A rule
for NPCs can switch that off for the attacks it names, while the rule holds:

```yaml
MyPack.Katana.lock: [ "MeleeAttackLight", "MeleeAttackStrong" ]
```

The words are parts of the game's attack names, for example `Combo01MeleeAttackLight01` or
`SingleMeleeAttackStrong02`. A locked attacker moves only as the clip's root motion says and
can turn slowly in the wind-up, so the clips must carry the forward movement themselves.
Tested in game on 2.51: locked attackers moved exactly as far as the clip says.

A clip holds its root motion twice in the `.anims` file: in the animation itself, and as
`motionExtraction`, which is what the game moves the NPC by. Importing a changed `.glb` with
WolvenKit only replaces the first, so the NPC keeps the original clip's lunge.
`src/set_root_motion.py` writes the second from the first, and its `check` mode shows where
the two differ.

An NPC right in front of the target is blocked: the clip's forward movement is dropped while the
feet keep stepping. Attacks made to be used at close range look best almost on the spot.

### Editing rules while playing

With `KineticOverride.debug: true`, the test window's "Live condition editor" reads the
rules from the engine and lets you change a rule's conditions and rank, or add a rule
for a switch that already exists, without restarting. Edits last until the game restarts;
"Save edits as .yaml lines" writes them in the form to paste into the pack.

### Test / example pack with no animation files: Night City Moods

`examples\night-city-moods` is a complete pack that ships no animation files at all. The game
already has walk styles made for a few scripted characters (drunk, in pain, cold, sad, old
and more, under `base\animations\npc\generic_characters\*\locomotion\crowd`). Each has the
same ten standing and walking clips as the normal walk set, on the same skeleton. The pack
gives them to ordinary citizens and lets rules pick who uses them:

| Rule | Conditions | Men | Women |
|---|---|---|---|
| Hurt | `health < 50` | pained walk | slow hunched walk |
| Drunk | `time 21-5`, `chance 30`, `not combat` | stagger | (the game has no such set) |
| Rain | `rain`, `chance 50`, `not combat` | hugging themselves | head down |

Tested in game in December 2026. `src\build_moods.ps1` installs it into the test mod.

### Combat test packs: Combat Wounds and Corpo Drill

Both are test / example packs in `examples\`, are not in any release yet, and were
tried in game on 2026-12-15.

**Combat Wounds** (`examples\combat-wounds`, one `.yaml`, no `.xl`) shows that a rule
can drive a switch the game already put on its fighters. Gang and corpo entities
carry "wounded" sets behind `woundedLocomotion_l_leg`, `_r_leg`, `_l_arm` and
`_r_arm`. The leg rule turns one on below 45 percent health, and hurt fighters limp,
also in the middle of a fight. The arm rule taught a lesson: that switch only swaps
the walking set, while the game's own wounded state also changes the weapon hand and
the shooting set. Driven alone on a man with a rifle out, it leaves an arm pointing
in the air. The rule now only applies with no weapon drawn and outside combat. When
you drive a game switch, check what else the game changes together with it.

**Corpo Drill** (`examples\corpo-drill`) is a first moveset swap. The game's gang
rifle set and corpo rifle set use the same rig and share 26 of 27 clip names (aiming,
recoil, reloads, equip, grenade throws, melee). The pack puts the corpo set on Tyger
Claws men at priority 125, just under their normal weapon sets (126 to 128), behind
a rule `weapon rifle`. In game the clip lengths on Tyger Claws riflemen matched the
corpo set while Maelstrom riflemen next to them kept the gang set. By eye the
difference is slight, because the two sets are similar. Not yet done: a before and
after on the same fighter.

### Target groups

ArchiveXL needs every target entity by its exact path, and with Phantom Liberty most
characters have a base copy and an `ep1` copy. To avoid listing them by hand, write the
`.xl` as a source file with group names and let the pack tool expand it:

```yaml
animations:
  - entity:
      - group:citizen_wa
      - group:crowd_wa
    set: my_pack\anims\walk.anims
    priority: 60
    vars: [MyPack_Walk]
```

```
.\packtool\Expand-Pack.ps1 -In MyPack.xl.src -Out MyPack.xl
.\packtool\Expand-Pack.ps1 -List
```

A group is `<category>_<body>`. Categories: `citizen`, `crowd` (the light crowd
entities), `gang`, `corpo`, `service`, `npc` (all five together) and `player`. Bodies
follow the game's entity names: `wa` and `ma` are the average female and male bodies,
`mb` the big male body, and so on. An animation only fits the body it was made for, so
there is no group that mixes bodies. For example the heavier women on the street are
`citizen_waf`, not `citizen_wa`: a walk made for `wa` skips them unless the pack also
ships a `waf` version and targets `group:citizen_waf` with it. The lists are plain text in `packtool\groups` and
were built from the 2.51 game files with `src\make_groups.ps1`. Named characters and
quest-only entities are in no group: list those by path.

Tested in game on 2.51: the sample set on `citizen_wa` and `crowd_wa` (63 entities)
showed on street women within range and left a `waf` woman untouched.

### Packs for V

Tested on 2.51 with a female V: a set gated by a switch, turned on by a `time` rule.

- Add the set to all four player entities, or it is missing in some situations:
  `base\characters\entities\player\player_wa_fpp.ent`, `player_wa_tpp.ent`, and the
  Phantom Liberty copies `ep1\characters\entities\player\player_wa_fpp_ep1.ent` and
  `player_wa_tpp_ep1.ent`. Male V (`player_ma_*`) should work the same way but is untested.
- First-person V is driven by `base\animations\player\female\body\player_locomotion.anims`
  (priority 200, clips such as `fpp_idle_stand`, `fpp_walk_*`, `fpp_jog_*`).
- V's rig is driven by control and IK joints (`Torso_COG_Control_JNT` and the IK joints
  under `Root`). Rotating or moving a single arm, spine or `Hips` bone in a clip shows
  nothing in game. The test set that worked moved every child of `Root`.
- The game has no third-person camera, so check results in V's shadow, a mirror or
  photo mode.

### Timing of melee attack clips

Read from the 2.51 scripts, animation graph and TweakDB, and checked against the game's
own katana clips. Logged in fights since: V's damage moments and the NPC's hits land as
described here.

- **V.** The game does not play an attack clip at its own speed. It plays the part under
  each `Phase` event in the time the attack's record gives: `startup`, `active` and
  `recover` in `startupDuration`, `activeDuration` and `recoverDuration`. Damage comes at
  `attackEffectDelay`. For a katana at attack speed 1 that is 0.1 + 0.167 + 0.6 s with
  damage at 0.14 s for light attacks (0.15 s for the second one), 0.2 + 0.367 + 0.4 s with
  damage at 0.21 s for finishers, and the same phases with damage at 0.25 s for heavy
  attacks. Place the phases so that the blade is fastest at that moment. The `_hit` clip
  takes over when a blow lands and plays at its own speed.
- **NPCs.** Most melee attacks last as long as the clip's own `startup` and `loop` phases.
  Damage comes a fixed time into `loop`: 0.05 s for the Tyger Claws katana man (logged in a
  fight), 0.16 s for other attackers, and whatever follows the loop is cut off. Make the
  loop at least 6 frames long and start it about 3 frames before the blow, which suits
  both. A loop that ends before the damage time deals none.

### Feet of converted NPC clips

Clips converted from another game look wrong in the legs although every pose is right, unless:

- the forward movement is in the root motion (`reference_joint`) and matches the standing
  foot. The game adds it on top of whatever the body does inside the clip;
- the soles are level and on the floor. A foot bone can rest at another angle in the other
  game, and then points its toes into the ground all the time;
- each clip ends exactly as the next one starts, the place over the root included. In the
  game's own katana set that difference is 0 cm at nearly every change.

`src\plant_feet.py` does this for a converted set and `src\check_npc_set.py` checks it
against the game's own. The converted test set passes the check and runs in game.

### Switches are held back while the game loads

Flipping a switch in the first seconds after a save loads crashes the game at random
addresses. With flips disabled the same loads were clean 3 of 3 times, and with flips
delayed they were clean 3 of 3 times, including more than 400 flips at once later on.
Flips on characters that do not have the switch were always harmless.

The engine therefore waits. It treats the game as loading while a save lock with the
reason `LoadingScreen` or `MainMenu` is held (`GameInstance.IsSavingLocked`), then waits
`startDelay` seconds after loading ends, and `characterDelay` seconds after each
character attaches, before it flips anything on that character. With the defaults below
three loads out of three were clean.

Settings, in `r6\tweaks\KineticOverride\KineticOverride.yaml`:

| Flat | Default | Meaning |
| --- | --- | --- |
| `KineticOverride.startDelay` | `3.0` | Seconds to wait after loading ends. |
| `KineticOverride.characterDelay` | `2.0` | Seconds to wait after a character attaches. |
| `KineticOverride.dryRun` | `false` | Evaluate rules and count flips, but apply none. |
| `KineticOverride.debug` | `false` | Keep live readouts for debug tools (the CET probe window). The engine itself never draws on screen. |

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

- Male V.
- Test the conditions marked "No" or "Detection only" above, and add more (fear, location, faction).
- A per-character "ready" signal from the game, to replace the fixed waits after loading.
- Rules for which clips a set must contain and how sets blend.
- An animation log: which sets and switches a character has, which rule replaced what, and
  which set is supplying each clip. The game has no call for "the clip playing now", but
  `GetAnimationDuration(clipName)` follows switched sets (a hurt man's `walk_0` reads 3.47 s,
  3.00 s in the rain, 7.17 s drunk, 3.10 s normally), so a clip's length identifies its set.
- A live condition editor.

## Repository layout

| Path | What it is |
| --- | --- |
| `mod\r6\scripts\KineticOverride\` | The condition engine (redscript). |
| `mod\r6\tweaks\KineticOverride\` | The engine's settings file. |
| `examples\sample-pack\` | Sample pack: `.xl.src` (sets, switches, target groups) and `.yaml` (rules). |
| `examples\night-city-moods\` | Example pack with no animation files: citizens use the game's own drunk, pained and rain walks under rules. |
| `packtool\` | `Expand-Pack.ps1` and the group lists, for pack authors. |
| `src\build_release.ps1` | Builds the release zips into `dist\`. |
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

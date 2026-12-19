// Kinetic Override: condition engine, version 1.
// Animation packs add their sets with ArchiveXL (.xl file, each set gated by a
// named switch) and describe WHEN each switch is on in a TweakXL .yaml file.
// This script reads those rules, tracks NPCs as they attach, checks the rules
// twice a second and flips a switch on one character when its result changes.
//
// Rule format (r6\tweaks\<pack>.yaml):
//   KineticOverride.rules:
//     $type: array:String
//     $value:
//       - !append-once MyPack.MyRule
//   MyPack.MyRule.switch: n"MyPack_Switch"
//   MyPack.MyRule.when: [ "distance < 4", "time 20-6", "not combat" ]
// All conditions of a rule must hold. Several rules may share one switch; the
// switch is on when any of them holds.
module KineticOverride

enum KOKind {
  DistanceLess = 0,
  DistanceMore = 1,
  Time = 2,
  Combat = 3,
  Alerted = 4,
  HealthLess = 5,
  HealthMore = 6,
  Rain = 7,
  Crowd = 8,
  PlayerCombat = 9,
  Chance = 10,
  // V's own state. Meant for rules with target player, usable in any rule.
  Crouching = 11,
  Sprinting = 12,
  Weapon = 13,
  Melee = 14,
  Ranged = 15,
  Vehicle = 16,
  Swimming = 17,
  WeaponType = 18,
  ThirdPerson = 19
}

// Values that are the same for every NPC during one tick.
public class KOEnv {
  public let game: GameInstance;
  public let hasPlayer: Bool;
  public let playerPos: Vector4;
  public let playerCombat: Bool;
  public let hour: Int32;
  public let rain: Bool;
  public let crouching: Bool;
  public let sprinting: Bool;
  public let weapon: Bool;
  public let melee: Bool;
  public let ranged: Bool;
  public let vehicle: Bool;
  public let swimming: Bool;
  // The active camera is away from V's head (any third-person camera mod, photo mode).
  public let thirdPerson: Bool;
  // For the status line: the active camera's distance from V's head line (-1 = the game gave no camera)
  // and how far the first-person camera has been moved from its own place (camera mods do that).
  public let camDist: Float;
  public let fppOffset: Float;
  public let camGap: Float;
  // The held weapon's game type in lower case without its prefix: "handgun",
  // "katana", "fists", "mantisblades" (from Wea_Handgun, Cyb_MantisBlades, ...).
  public let weaponType: String;

  // Reads V's stance, weapon and vehicle state once per tick.
  public func ReadPlayer(player: ref<PlayerPuppet>) -> Void {
    let board = player.GetPlayerStateMachineBlackboard();
    if IsDefined(board) {
      let defs = GetAllBlackboardDefs().PlayerStateMachine;
      let locomotion = board.GetInt(defs.Locomotion);
      this.crouching = locomotion == EnumInt(gamePSMLocomotionStates.Crouch)
        || locomotion == EnumInt(gamePSMLocomotionStates.CrouchSprint)
        || locomotion == EnumInt(gamePSMLocomotionStates.CrouchDodge);
      this.sprinting = locomotion == EnumInt(gamePSMLocomotionStates.Sprint)
        || locomotion == EnumInt(gamePSMLocomotionStates.CrouchSprint);
      this.vehicle = board.GetInt(defs.Vehicle) != EnumInt(gamePSMVehicle.Default);
      this.swimming = board.GetInt(defs.Swimming) != EnumInt(gamePSMSwimming.Default);
    }
    this.camDist = KOEnv.CameraDistance(player);
    this.fppOffset = KOEnv.FppCameraOffset(player);
    this.camGap = KOEnv.CameraGap(player);
    this.thirdPerson = this.camGap > 0.25 || this.fppOffset > 0.45 || this.camDist > 0.7;
    let held = GameInstance.GetTransactionSystem(this.game).GetItemInSlot(player, t"AttachmentSlots.WeaponRight") as WeaponObject;
    if IsDefined(held) {
      this.weapon = true;
      this.melee = held.IsMelee();
      this.ranged = held.IsRanged();
      let type = WeaponObject.GetWeaponType(held.GetItemID());
      let name = StrLower(EnumValueToString("gamedataItemType", Cast<Int64>(EnumInt(type))));
      name = StrReplace(name, "wea_", "");
      this.weaponType = StrReplace(name, "cyb_", "");
    }
  }

  // True when the active camera is not V's own first-person camera (CameraGap), when a mod moved that camera,
  // or when the camera is more than 0.7 m from the line V's head moves on (0.9 to 1.8 m above her feet).
  public static func CameraAway(player: ref<PlayerPuppet>) -> Bool {
    return KOEnv.CameraGap(player) > 0.25 || KOEnv.FppCameraOffset(player) > 0.45 || KOEnv.CameraDistance(player) > 0.7;
  }

  // Distance between the active camera and V's own first-person camera. In first person they are the same
  // camera (0 m, however V moves); any other camera (Immersive Third Person, its front view at about 0.45 m
  // from her head, photo mode) is apart from it. -1 = the game gave no active camera.
  public static func CameraGap(player: ref<PlayerPuppet>) -> Float {
    let cam: Transform;
    let fpp = player.GetFPPCameraComponent();
    if !IsDefined(fpp) || !GameInstance.GetCameraSystem(player.GetGame()).GetActiveCameraWorldTransform(cam) {
      return -1.0;
    }
    return Vector4.Distance(Transform.GetPosition(cam), Matrix.GetTranslation(fpp.GetLocalToWorld()));
  }

  public static func CameraDistance(player: ref<PlayerPuppet>) -> Float {
    let cam: Transform;
    if !GameInstance.GetCameraSystem(player.GetGame()).GetActiveCameraWorldTransform(cam) {
      return -1.0;
    }
    let c = Transform.GetPosition(cam);
    let feet = player.GetWorldPosition();
    let dz = c.Z - feet.Z;
    let up = 0.0;
    if dz > 1.8 { up = dz - 1.8; } else { if dz < 0.9 { up = 0.9 - dz; } }
    let dx = c.X - feet.X;
    let dy = c.Y - feet.Y;
    return SqrtF(dx * dx + dy * dy + up * up);
  }

  // Length of the first-person camera component's local offset (about 0 in first person).
  public static func FppCameraOffset(player: ref<PlayerPuppet>) -> Float {
    let cam = player.GetFPPCameraComponent();
    if !IsDefined(cam) { return 0.0; }
    return Vector4.Length(cam.GetLocalPosition());
  }

  // For the status line.
  public func DescribePlayer() -> String {
    let text = "";
    if this.crouching { text += " crouching"; }
    if this.sprinting { text += " sprinting"; }
    if this.weapon { text += " weapon(" + this.weaponType + ")"; }
    if this.melee { text += " melee"; }
    if this.ranged { text += " ranged"; }
    if this.vehicle { text += " vehicle"; }
    if this.swimming { text += " swimming"; }
    if this.thirdPerson { text += " third_person"; }
    text += " cam " + FloatToStringPrec(this.camGap, 2) + "/" + FloatToStringPrec(this.camDist, 2) + "/" + FloatToStringPrec(this.fppOffset, 2);
    if this.playerCombat { text += " combat"; }
    return StrLen(text) == 0 ? " none" : text;
  }
}

public class KOCondition {
  public let kind: KOKind;
  public let negate: Bool;
  public let a: Float;
  public let b: Float;
  public let text: String;
  // The condition as the pack wrote it, for the live editor.
  public let source: String;

  // Returns null when the text is not understood.
  public static func Parse(text: String) -> ref<KOCondition> {
    let parts = StrSplit(StrLower(text), " ");
    let tokens: array<String>;
    for part in parts {
      if StrLen(part) > 0 {
        ArrayPush(tokens, part);
      }
    }
    let c = new KOCondition();
    let n = ArraySize(tokens);
    let i = 0;
    if n > 0 && Equals(tokens[0], "not") {
      c.negate = true;
      i = 1;
    }
    if i >= n {
      return null;
    }
    let word = tokens[i];
    let extra = n - i - 1;
    if extra == 0 {
      if Equals(word, "combat") { c.kind = KOKind.Combat; return c; }
      if Equals(word, "alerted") { c.kind = KOKind.Alerted; return c; }
      if Equals(word, "rain") { c.kind = KOKind.Rain; return c; }
      if Equals(word, "crowd") { c.kind = KOKind.Crowd; return c; }
      if Equals(word, "player_combat") { c.kind = KOKind.PlayerCombat; return c; }
      if Equals(word, "crouching") { c.kind = KOKind.Crouching; return c; }
      if Equals(word, "sprinting") { c.kind = KOKind.Sprinting; return c; }
      if Equals(word, "weapon") { c.kind = KOKind.Weapon; return c; }
      if Equals(word, "melee") { c.kind = KOKind.Melee; return c; }
      if Equals(word, "ranged") { c.kind = KOKind.Ranged; return c; }
      if Equals(word, "vehicle") { c.kind = KOKind.Vehicle; return c; }
      if Equals(word, "swimming") { c.kind = KOKind.Swimming; return c; }
      if Equals(word, "third_person") { c.kind = KOKind.ThirdPerson; return c; }
      return null;
    }
    if extra == 1 {
      if Equals(word, "weapon") {
        c.kind = KOKind.WeaponType;
        c.text = tokens[i + 1];
        return c;
      }
      if Equals(word, "chance") {
        c.kind = KOKind.Chance;
        c.a = StringToFloat(tokens[i + 1]);
        return c;
      }
      if Equals(word, "time") {
        let hours = StrSplit(tokens[i + 1], "-");
        if ArraySize(hours) != 2 {
          return null;
        }
        c.kind = KOKind.Time;
        c.a = StringToFloat(hours[0]);
        c.b = StringToFloat(hours[1]);
        return c;
      }
      return null;
    }
    if extra == 2 {
      let less = Equals(tokens[i + 1], "<");
      if !less && !Equals(tokens[i + 1], ">") {
        return null;
      }
      c.a = StringToFloat(tokens[i + 2]);
      if Equals(word, "distance") {
        c.kind = less ? KOKind.DistanceLess : KOKind.DistanceMore;
        return c;
      }
      if Equals(word, "health") {
        c.kind = less ? KOKind.HealthLess : KOKind.HealthMore;
        return c;
      }
    }
    return null;
  }

  // distance: metres from V to this NPC (negative when V is not available).
  // roll: this NPC's fixed 0-99 number for the rule, used by "chance".
  public func Holds(npc: ref<ScriptedPuppet>, distance: Float, roll: Int32, env: ref<KOEnv>) -> Bool {
    let result = false;
    switch this.kind {
      case KOKind.DistanceLess:
        result = distance >= 0.0 && distance < this.a;
        break;
      case KOKind.DistanceMore:
        result = distance > this.a;
        break;
      case KOKind.Time:
        let from = Cast<Int32>(this.a);
        let to = Cast<Int32>(this.b);
        if from <= to {
          result = env.hour >= from && env.hour < to;
        } else {
          result = env.hour >= from || env.hour < to;
        }
        break;
      case KOKind.Combat:
        // V has no NPC state: in a rule for V, "combat" means V is in combat.
        if IsDefined(npc as PlayerPuppet) {
          result = env.playerCombat;
        } else {
          result = Equals(npc.GetHighLevelStateFromBlackboard(), gamedataNPCHighLevelState.Combat);
        }
        break;
      case KOKind.Alerted:
        result = !IsDefined(npc as PlayerPuppet) && Equals(npc.GetHighLevelStateFromBlackboard(), gamedataNPCHighLevelState.Alerted);
        break;
      case KOKind.Crouching:
        result = env.crouching;
        break;
      case KOKind.Sprinting:
        result = env.sprinting;
        break;
      // The weapon words read V's weapon in a rule for V, and the NPC's own drawn
      // weapon in a rule for NPCs (a holstered weapon does not count).
      case KOKind.Weapon:
        if IsDefined(npc as PlayerPuppet) {
          result = env.weapon;
        } else {
          result = IsDefined(KOCondition.NpcWeapon(npc, env));
        }
        break;
      case KOKind.Melee:
        if IsDefined(npc as PlayerPuppet) {
          result = env.melee;
        } else {
          let heldMelee = KOCondition.NpcWeapon(npc, env);
          result = IsDefined(heldMelee) && heldMelee.IsMelee();
        }
        break;
      case KOKind.Ranged:
        if IsDefined(npc as PlayerPuppet) {
          result = env.ranged;
        } else {
          let heldRanged = KOCondition.NpcWeapon(npc, env);
          result = IsDefined(heldRanged) && heldRanged.IsRanged();
        }
        break;
      case KOKind.Vehicle:
        result = env.vehicle;
        break;
      case KOKind.Swimming:
        result = env.swimming;
        break;
      case KOKind.ThirdPerson:
        result = env.thirdPerson;
        break;
      case KOKind.WeaponType:
        if IsDefined(npc as PlayerPuppet) {
          result = env.weapon && Equals(env.weaponType, this.text);
        } else {
          let heldTyped = KOCondition.NpcWeapon(npc, env);
          result = IsDefined(heldTyped) && Equals(KOCondition.WeaponTypeName(heldTyped), this.text);
        }
        break;
      case KOKind.HealthLess:
        result = KOCondition.HealthPercent(npc, env) < this.a;
        break;
      case KOKind.HealthMore:
        result = KOCondition.HealthPercent(npc, env) > this.a;
        break;
      case KOKind.Rain:
        result = env.rain;
        break;
      case KOKind.Crowd:
        result = npc.IsCrowd();
        break;
      case KOKind.PlayerCombat:
        result = env.playerCombat;
        break;
      case KOKind.Chance:
        result = Cast<Float>(roll) < this.a;
        break;
    }
    return this.negate ? !result : result;
  }

  // The weapon an NPC has drawn: right hand first, then left.
  public static func NpcWeapon(npc: ref<ScriptedPuppet>, env: ref<KOEnv>) -> ref<WeaponObject> {
    let items = GameInstance.GetTransactionSystem(env.game);
    let held = items.GetItemInSlot(npc, t"AttachmentSlots.WeaponRight") as WeaponObject;
    if !IsDefined(held) {
      held = items.GetItemInSlot(npc, t"AttachmentSlots.WeaponLeft") as WeaponObject;
    }
    return held;
  }

  // "handgun", "katana", "fists", ... from Wea_Handgun, Cyb_MantisBlades, ...
  public static func WeaponTypeName(held: ref<WeaponObject>) -> String {
    let type = WeaponObject.GetWeaponType(held.GetItemID());
    let name = StrLower(EnumValueToString("gamedataItemType", Cast<Int64>(EnumInt(type))));
    name = StrReplace(name, "wea_", "");
    return StrReplace(name, "cyb_", "");
  }

  private static func HealthPercent(npc: ref<ScriptedPuppet>, env: ref<KOEnv>) -> Float {
    return GameInstance.GetStatPoolsSystem(env.game).GetStatPoolValue(Cast<StatsObjectID>(npc.GetEntityID()), gamedataStatPoolType.Health, true);
  }
}

public class KORule {
  public let name: String;
  public let switchIndex: Int32;
  // true: the rule is about V. false: about NPCs.
  public let forPlayer: Bool;
  // Higher wins, 0 is the default and the lowest. When several rules hold on one
  // character, only those with the highest rank keep their switch on.
  public let rank: Int32;
  // The rule's ".lock" flat if the pack filled it in: attacks in which the AI may not steer.
  public let lock: TweakDBID;
  public let conditions: array<ref<KOCondition>>;

  public func Holds(npc: ref<ScriptedPuppet>, distance: Float, roll: Int32, env: ref<KOEnv>) -> Bool {
    for condition in this.conditions {
      if !condition.Holds(npc, distance, roll, env) {
        return false;
      }
    }
    return true;
  }
}

public class KOTracked {
  public let npc: wref<ScriptedPuppet>;
  public let isPlayer: Bool;
  // Ticks this character has been tracked while no loading screen was up.
  public let ticks: Int32;
  // One entry per switch: what we last told the game.
  public let state: array<Bool>;
  // One entry per rule: fixed random number 0-99.
  public let rolls: array<Int32>;
}

// Attach callbacks and delay callbacks can run on worker threads, several at once.
// All state changes therefore go through the system's request queue, which the
// game processes one at a time.
public class KORegisterRequest extends ScriptableSystemRequest {
  public let npc: wref<ScriptedPuppet>;
  public let isPlayer: Bool;
}

public class KOTickRequest extends ScriptableSystemRequest {}

public class KOTick extends DelayCallback {
  public let system: wref<KineticOverrideSystem>;

  public func Call() -> Void {
    let system = this.system;
    if IsDefined(system) {
      // Never touch the system's state from here: hand over to its request queue.
      system.QueueRequest(new KOTickRequest());
    }
  }
}

public class KineticOverrideSystem extends ScriptableSystem {
  private let rules: array<ref<KORule>>;
  private let switches: array<CName>;
  private let tracked: array<ref<KOTracked>>;
  private let trackedPlayer: wref<ScriptedPuppet>;
  private let scratch: array<Bool>;
  private let holds: array<Bool>;
  private let loaded: Bool;
  private let skipped: Int32;
  private let locking: Int32;
  private let ticking: Bool;
  // Debug: with the flat KineticOverride.dryRun set to true, rules are checked but
  // no switch is ever flipped. calls counts the flips made (or skipped).
  private let dryRun: Bool;
  // Ready flag. The world is ready when the game reports no loading screen (the
  // LoadingScreen save lock) and V exists, for startTicks ticks in a row. A character
  // is ready after characterTicks ticks in a ready world. One tick is half a second
  // of real time; sim time is not used because it can jump during a load.
  private let startTicks: Int32;
  private let characterTicks: Int32;
  private let readyTicks: Int32;
  private let loadingTicks: Int32;
  private let worldReady: Bool;
  private let calls: Int32;
  // V's state as the last tick saw it, for the status line.
  private let playerState: String;
  // With the flat KineticOverride.debug set to true, the engine keeps readouts for
  // debug tools (PlayerState, DescribeNpc). Off by default: no work is done for them.
  private let debug: Bool;

  public static func Version() -> String {
    return "0.1.0";
  }

  public static func Get(game: GameInstance) -> ref<KineticOverrideSystem> {
    return GameInstance.GetScriptableSystemsContainer(game).Get(n"KineticOverride.KineticOverrideSystem") as KineticOverrideSystem;
  }

  private func OnAttach() -> Void {
    this.LoadRules();
  }

  // Reads every rule that packs listed in the TweakDB flat KineticOverride.rules.
  private func LoadRules() -> Void {
    if this.loaded {
      return;
    }
    this.loaded = true;
    this.dryRun = TweakDBInterface.GetBool(t"KineticOverride.dryRun", false);
    this.debug = TweakDBInterface.GetBool(t"KineticOverride.debug", false);
    this.playerState = this.debug ? " (waiting for the game world)" : " (debug off)";
    this.startTicks = CeilF(TweakDBInterface.GetFloat(t"KineticOverride.startDelay", 3.0) / 0.5);
    this.characterTicks = CeilF(TweakDBInterface.GetFloat(t"KineticOverride.characterDelay", 2.0) / 0.5);
    let names = TweakDBInterface.GetStringArray(t"KineticOverride.rules");
    for name in names {
      let switchName = TweakDBInterface.GetCName(TDBID.Create(name + ".switch"), n"None");
      let texts = TweakDBInterface.GetStringArray(TDBID.Create(name + ".when"));
      let rule = new KORule();
      rule.name = name;
      rule.forPlayer = Equals(TweakDBInterface.GetCName(TDBID.Create(name + ".target"), n"npc"), n"player");
      rule.rank = TweakDBInterface.GetInt(TDBID.Create(name + ".rank"), 0);
      let lockFlat = TDBID.Create(name + ".lock");
      // the array goes through a local: ArraySize on a call's result is 0 in game
      let lockWords = TweakDBInterface.GetStringArray(lockFlat);
      if !rule.forPlayer && ArraySize(lockWords) > 0 {
        rule.lock = lockFlat;
        this.locking += 1;
      }
      let ok = NotEquals(switchName, n"None");
      if !ok {
        FTLog("[KineticOverride] rule " + name + " skipped: no switch");
      }
      for text in texts {
        let condition = KOCondition.Parse(text);
        if IsDefined(condition) {
          condition.source = text;
          ArrayPush(rule.conditions, condition);
        } else {
          ok = false;
          FTLog("[KineticOverride] rule " + name + " skipped: cannot read condition '" + text + "'");
        }
      }
      if ok {
        let index = ArrayFindFirst(this.switches, switchName);
        if index < 0 {
          ArrayPush(this.switches, switchName);
          index = ArraySize(this.switches) - 1;
        }
        rule.switchIndex = index;
        ArrayPush(this.rules, rule);
      } else {
        this.skipped += 1;
      }
    }
    FTLog("[KineticOverride] " + this.Describe());
  }

  // For the CET probe window and the log.
  public func Describe() -> String {
    return "v" + KineticOverrideSystem.Version() + ", " + IntToString(ArraySize(this.rules)) + " rules, " + IntToString(ArraySize(this.switches)) + " switches, "
      + IntToString(this.skipped) + " skipped, " + IntToString(this.locking) + " with lock, " + IntToString(ArraySize(this.tracked)) + " tracked, " + IntToString(this.calls) + " switch flips" + (this.dryRun ? " (dry run: none applied)" : "")
      + (this.worldReady ? ", world ready" : ", world NOT ready") + ", loading seen for " + IntToString(this.loadingTicks) + " ticks"
      + ", V:" + this.playerState;
  }

  // V's state as the last tick saw it, for on-screen debug readouts.
  public func PlayerState() -> String {
    return this.playerState;
  }

  // ---- Live condition editor: read the rules and change their conditions while playing.
  // Changes last until the game restarts; the pack's .yaml is not touched.
  public func RuleCount() -> Int32 {
    return ArraySize(this.rules);
  }

  public func RuleName(index: Int32) -> String {
    if index < 0 || index >= ArraySize(this.rules) {
      return "";
    }
    return this.rules[index].name;
  }

  public func RuleSwitch(index: Int32) -> String {
    if index < 0 || index >= ArraySize(this.rules) {
      return "";
    }
    return NameToString(this.switches[this.rules[index].switchIndex]);
  }

  public func RuleForPlayer(index: Int32) -> Bool {
    if index < 0 || index >= ArraySize(this.rules) {
      return false;
    }
    return this.rules[index].forPlayer;
  }

  // The rule's conditions as one line, separated by ";".
  public func RuleConditions(index: Int32) -> String {
    if index < 0 || index >= ArraySize(this.rules) {
      return "";
    }
    let line = "";
    for condition in this.rules[index].conditions {
      if StrLen(line) > 0 {
        line += "; ";
      }
      line += condition.source;
    }
    return line;
  }

  // Replaces a rule's conditions. text: conditions separated by ";" (empty = always on).
  // Returns "ok" or what could not be read; on an error nothing is changed.
  // Only works while KineticOverride.debug is true.
  public func SetRuleConditions(index: Int32, text: String) -> String {
    if !this.debug {
      return "editing needs KineticOverride.debug: true";
    }
    if index < 0 || index >= ArraySize(this.rules) {
      return "no such rule";
    }
    let parsed: array<ref<KOCondition>>;
    let problem = this.ParseList(text, parsed);
    if StrLen(problem) > 0 {
      return problem;
    }
    this.rules[index].conditions = parsed;
    FTLog("[KineticOverride] rule " + this.rules[index].name + " edited live: " + text);
    return "ok";
  }

  // Reads "a; b; c" into conditions. Returns "" or what could not be read.
  private func ParseList(text: String, out parsed: array<ref<KOCondition>>) -> String {
    let parts = StrSplit(text, ";");
    for part in parts {
      // skip pieces that are empty or only spaces (a trailing ";" for example)
      let blank = true;
      let words = StrSplit(part, " ");
      for word in words {
        if StrLen(word) > 0 {
          blank = false;
        }
      }
      if !blank {
        let condition = KOCondition.Parse(part);
        if !IsDefined(condition) {
          return "cannot read condition '" + part + "'";
        }
        condition.source = part;
        ArrayPush(parsed, condition);
      }
    }
    return "";
  }

  public func RuleRank(index: Int32) -> Int32 {
    if index < 0 || index >= ArraySize(this.rules) {
      return 0;
    }
    return this.rules[index].rank;
  }

  // Rank decides which rule wins when several hold on one character (see KORule.rank).
  public func SetRuleRank(index: Int32, rank: Int32) -> String {
    if !this.debug {
      return "editing needs KineticOverride.debug: true";
    }
    if index < 0 || index >= ArraySize(this.rules) {
      return "no such rule";
    }
    this.rules[index].rank = rank < 0 ? 0 : rank;
    FTLog("[KineticOverride] rule " + this.rules[index].name + " rank set live: " + IntToString(this.rules[index].rank));
    return "ok";
  }

  // Adds a rule while playing. The switch must be one that a pack's .xl file (or the
  // game) already put on the characters; a rule cannot add animation sets.
  public func AddRule(name: String, switchName: String, forPlayer: Bool, rank: Int32, text: String) -> String {
    if !this.debug {
      return "editing needs KineticOverride.debug: true";
    }
    if StrLen(name) == 0 || StrLen(switchName) == 0 {
      return "a rule needs a name and a switch";
    }
    for existing in this.rules {
      if Equals(existing.name, name) {
        return "a rule with that name exists";
      }
    }
    let rule = new KORule();
    let problem = this.ParseList(text, rule.conditions);
    if StrLen(problem) > 0 {
      return problem;
    }
    rule.name = name;
    rule.forPlayer = forPlayer;
    rule.rank = rank < 0 ? 0 : rank;
    let switchCName = StringToName(switchName);
    let index = ArrayFindFirst(this.switches, switchCName);
    if index < 0 {
      ArrayPush(this.switches, switchCName);
      index = ArraySize(this.switches) - 1;
    }
    rule.switchIndex = index;
    ArrayPush(this.rules, rule);
    FTLog("[KineticOverride] rule " + name + " added live: switch " + switchName + ", when " + text);
    return "ok";
  }

  // Removes a rule while playing. Its switch goes off at the next tick unless another
  // rule still drives it.
  public func RemoveRule(index: Int32) -> String {
    if !this.debug {
      return "editing needs KineticOverride.debug: true";
    }
    if index < 0 || index >= ArraySize(this.rules) {
      return "no such rule";
    }
    FTLog("[KineticOverride] rule " + this.rules[index].name + " removed live");
    ArrayErase(this.rules, index);
    // keep every character's per-rule rolls lined up with the rules
    for entry in this.tracked {
      if index < ArraySize(entry.rolls) {
        ArrayErase(entry.rolls, index);
      }
    }
    return "ok";
  }

  // What the conditions would read for one NPC right now, for debug readouts.
  // Changes no state, so it is safe to call from outside the request queue.
  public func DescribeNpc(npc: ref<ScriptedPuppet>) -> String {
    if !this.debug {
      return " (debug off)";
    }
    if !IsDefined(npc) || !npc.IsAttached() {
      return " nobody";
    }
    let game = this.GetGameInstance();
    let state = npc.GetHighLevelStateFromBlackboard();
    let text = " state " + EnumValueToString("gamedataNPCHighLevelState", Cast<Int64>(EnumInt(state)));
    if Equals(state, gamedataNPCHighLevelState.Combat) { text += " [combat]"; }
    if Equals(state, gamedataNPCHighLevelState.Alerted) { text += " [alerted]"; }
    if npc.IsCrowd() { text += " [crowd]"; }
    let health = GameInstance.GetStatPoolsSystem(game).GetStatPoolValue(Cast<StatsObjectID>(npc.GetEntityID()), gamedataStatPoolType.Health, true);
    text += " health " + IntToString(RoundF(health));
    let items = GameInstance.GetTransactionSystem(game);
    let held = items.GetItemInSlot(npc, t"AttachmentSlots.WeaponRight") as WeaponObject;
    if !IsDefined(held) {
      held = items.GetItemInSlot(npc, t"AttachmentSlots.WeaponLeft") as WeaponObject;
    }
    if IsDefined(held) { text += " weapon(" + KOCondition.WeaponTypeName(held) + ")"; }
    let player = GetPlayer(game);
    if IsDefined(player) {
      text += " dist " + IntToString(RoundF(Vector4.Distance(npc.GetWorldPosition(), player.GetWorldPosition())));
    }
    // Per rule: does it hold now (Y/n), this NPC's fixed roll, and what the engine
    // last told the game for the rule's switch (ON/off). Reads the tracked list
    // without the request queue, which is acceptable for a debug readout only.
    let entry: ref<KOTracked>;
    for candidate in this.tracked {
      if candidate.npc == npc {
        entry = candidate;
      }
    }
    if !IsDefined(entry) {
      return text + " | NOT TRACKED";
    }
    let env = this.MakeEnv();
    let distance = env.hasPlayer ? Vector4.Distance(npc.GetWorldPosition(), env.playerPos) : -1.0;
    text += " | ticks " + IntToString(entry.ticks);
    let r = 0;
    while r < ArraySize(this.rules) {
      let rule = this.rules[r];
      if !rule.forPlayer && r < ArraySize(entry.rolls) && rule.switchIndex < ArraySize(entry.state) {
        text += " " + rule.name + "=" + (rule.Holds(npc, distance, entry.rolls[r], env) ? "Y" : "n")
          + "/roll" + IntToString(entry.rolls[r]) + "/" + (entry.state[rule.switchIndex] ? "ON" : "off");
      }
      r += 1;
    }
    return text;
  }

  private func Register(npc: ref<ScriptedPuppet>, isPlayer: Bool) -> Void {
    this.LoadRules();
    if !IsDefined(npc) || ArraySize(this.rules) == 0 {
      return;
    }
    if isPlayer {
      if this.trackedPlayer == npc {
        return;
      }
      this.trackedPlayer = npc;
    }
    let entry = new KOTracked();
    entry.npc = npc;
    entry.isPlayer = isPlayer;
    let i = 0;
    while i < ArraySize(this.switches) {
      ArrayPush(entry.state, false);
      i += 1;
    }
    i = 0;
    while i < ArraySize(this.rules) {
      ArrayPush(entry.rolls, RandRange(0, 100));
      i += 1;
    }
    ArrayPush(this.tracked, entry);
    this.Schedule();
  }

  private final func OnKORegisterRequest(request: ref<KORegisterRequest>) -> Void {
    this.Register(request.npc, request.isPlayer);
  }

  private final func OnKOTickRequest(request: ref<KOTickRequest>) -> Void {
    this.Tick();
  }

  private func Schedule() -> Void {
    if this.ticking {
      return;
    }
    this.ticking = true;
    let tick = new KOTick();
    tick.system = this;
    GameInstance.GetDelaySystem(this.GetGameInstance()).DelayCallback(tick, 0.5, false);
  }

  // Reads everything that is the same for all characters right now.
  private func MakeEnv() -> ref<KOEnv> {
    let env = new KOEnv();
    env.game = this.GetGameInstance();
    let player = GetPlayer(env.game);
    env.hasPlayer = IsDefined(player);
    if env.hasPlayer {
      env.playerPos = player.GetWorldPosition();
      env.playerCombat = player.IsInCombat();
      env.ReadPlayer(player);
    }
    env.hour = GameTime.Hours(GameInstance.GetTimeSystem(env.game).GetGameTime());
    env.rain = GameInstance.GetWeatherSystem(env.game).GetRainIntensity() > 0.0;
    return env;
  }

  private func Tick() -> Void {
    this.ticking = false;
    let env = this.MakeEnv();
    if env.hasPlayer {
      // V can attach before this system exists, so pick V up here as well.
      this.Register(GetPlayer(env.game), true);
    }
    if env.hasPlayer && this.debug {
      this.playerState = env.DescribePlayer() + " | hour " + IntToString(env.hour) + (env.rain ? " rain" : "");
    }
    let loading = this.IsLoading(env.game);
    if loading {
      this.loadingTicks += 1;
    }
    if loading || !env.hasPlayer {
      this.readyTicks = 0;
    } else {
      this.readyTicks += 1;
    }
    this.worldReady = this.readyTicks >= this.startTicks;
    let switchCount = ArraySize(this.switches);
    ArrayResize(this.scratch, switchCount);
    let i = ArraySize(this.tracked) - 1;
    while i >= 0 {
      let entry = this.tracked[i];
      let npc: ref<ScriptedPuppet> = entry.npc;
      if !IsDefined(npc) {
        ArrayErase(this.tracked, i);
      } else if !loading && npc.IsAttached() {
        entry.ticks += 1;
        if this.worldReady && entry.ticks >= this.characterTicks {
          this.Evaluate(entry, npc, env, switchCount);
        }
      }
      i -= 1;
    }
    if ArraySize(this.tracked) > 0 {
      this.Schedule();
    }
  }

  // True while the game holds the save lock it sets during loading screens and menus.
  private func IsLoading(game: GameInstance) -> Bool {
    let locks: array<gameSaveLock>;
    GameInstance.IsSavingLocked(game, locks);
    for lock in locks {
      if Equals(lock.reason, gameSaveLockReason.LoadingScreen) || Equals(lock.reason, gameSaveLockReason.MainMenu) {
        return true;
      }
    }
    return false;
  }

  private func Evaluate(entry: ref<KOTracked>, npc: ref<ScriptedPuppet>, env: ref<KOEnv>, switchCount: Int32) -> Void {
    let distance = env.hasPlayer ? Vector4.Distance(npc.GetWorldPosition(), env.playerPos) : -1.0;
    let s = 0;
    while s < switchCount {
      this.scratch[s] = false;
      s += 1;
    }
    // Rules and switches can be added while playing: grow this character's lists to fit.
    while ArraySize(entry.state) < switchCount {
      ArrayPush(entry.state, false);
    }
    let ruleCount = ArraySize(this.rules);
    while ArraySize(entry.rolls) < ruleCount {
      ArrayPush(entry.rolls, RandRange(0, 100));
    }
    // Pass 1: which rules hold, and the highest rank among them.
    ArrayResize(this.holds, ruleCount);
    let topRank = 0;
    let r = 0;
    while r < ruleCount {
      let rule = this.rules[r];
      this.holds[r] = Equals(rule.forPlayer, entry.isPlayer) && rule.Holds(npc, distance, entry.rolls[r], env);
      if this.holds[r] && rule.rank > topRank {
        topRank = rule.rank;
      }
      r += 1;
    }
    // Pass 2: of the rules that hold, those with the highest rank turn their switch on.
    // Rules of equal rank all stay on, and the .xl priority decides between their sets.
    let lock: TweakDBID;
    r = 0;
    while r < ruleCount {
      let rule = this.rules[r];
      if this.holds[r] && rule.rank == topRank {
        this.scratch[rule.switchIndex] = true;
        if TDBID.IsValid(rule.lock) {
          lock = rule.lock;
        }
      }
      r += 1;
    }
    if !this.dryRun && NotEquals(npc.koLock, lock) {
      npc.koLock = lock;
    }
    s = 0;
    while s < switchCount {
      if NotEquals(this.scratch[s], entry.state[s]) {
        entry.state[s] = this.scratch[s];
        this.calls += 1;
        if !this.dryRun {
          AnimationControllerComponent.SetAnimWrapperWeight(npc, this.switches[s], this.scratch[s] ? 1.0 : 0.0);
        }
      }
      s += 1;
    }
  }
}

// Locked attacks. During a melee attack the game's AI slides an NPC towards its target (up to about 2 m)
// and turns it, on top of the clip's own movement. Clips made for locked attacks, as in Skyrim's MCO packs,
// then skate and twist on their feet. While a rule with ".lock" holds, the attacks it names (parts of the
// game's animation feature names) move only as their clip does; he may still turn, slowly, in the wind-up.
// Only a plain id is kept on the character: AI code can run beside the rule engine.
@addField(ScriptedPuppet)
public let koLock: TweakDBID;

@wrapMethod(TweakAIActionAbstract)
private final func GetSlideParams(context: ScriptExecutionContext, slideTarget: wref<GameObject>) -> ActionAnimationSlideParams {
  let params = wrappedMethod(context, slideTarget);
  let owner = ScriptExecutionContext.GetOwner(context) as ScriptedPuppet;
  if IsDefined(owner) && TDBID.IsValid(owner.koLock) && IsDefined(this.m_actionRecord.AnimData()) {
    let attack = NameToString(this.m_actionRecord.AnimData().AnimFeature());
    let words = TweakDBInterface.GetStringArray(owner.koLock);
    for word in words {
      if StrContains(attack, word) {
        params.usePositionSlide = false;
        if Equals(this.m_actionPhase, EAIActionPhase.Startup) {
          params.rotationSpeed = MinF(params.rotationSpeed, 120.0);
        } else {
          params.useRotationSlide = false;
        }
        break;
      }
    }
  }
  return params;
}

@wrapMethod(ScriptedPuppet)
protected cb func OnGameAttached() -> Bool {
  let result = wrappedMethod();
  let isPlayer = IsDefined(this as PlayerPuppet);
  if isPlayer || IsDefined(this as NPCPuppet) {
    let system = KineticOverrideSystem.Get(this.GetGame());
    if IsDefined(system) {
      let request = new KORegisterRequest();
      request.npc = this;
      request.isPlayer = isPlayer;
      system.QueueRequest(request);
    }
  }
  return result;
}

// Kinetic Override: condition engine, version 0 (probe).
// Tracks NPCs as they attach, evaluates each rule twice a second and flips the
// rule's animation switch on that one character when the result changes.
// The animation sets themselves are added by ArchiveXL (see the .xl file).
module KineticOverride

public class KORule {
  public let switchName: CName;
  // Player must be within this many metres. 0 or less = not checked.
  public let maxDistance: Float;
  // Only between 20:00 and 06:00 game time.
  public let nightOnly: Bool;

  public static func Create(switchName: CName, maxDistance: Float, nightOnly: Bool) -> ref<KORule> {
    let rule = new KORule();
    rule.switchName = switchName;
    rule.maxDistance = maxDistance;
    rule.nightOnly = nightOnly;
    return rule;
  }

  public func Matches(npc: ref<NPCPuppet>, player: ref<GameObject>, hour: Int32) -> Bool {
    if this.nightOnly && hour >= 6 && hour < 20 {
      return false;
    }
    if this.maxDistance > 0.0 {
      if !IsDefined(player) {
        return false;
      }
      if Vector4.Distance(npc.GetWorldPosition(), player.GetWorldPosition()) > this.maxDistance {
        return false;
      }
    }
    return true;
  }
}

public class KOTracked {
  public let npc: wref<NPCPuppet>;
  public let state: array<Bool>;
}

public class KOTick extends DelayCallback {
  public let system: wref<KineticOverrideSystem>;

  public func Call() -> Void {
    let system = this.system;
    if IsDefined(system) {
      system.Tick();
    }
  }
}

public class KineticOverrideSystem extends ScriptableSystem {
  private let rules: array<ref<KORule>>;
  private let tracked: array<ref<KOTracked>>;
  private let ticking: Bool;

  public static func Get(game: GameInstance) -> ref<KineticOverrideSystem> {
    return GameInstance.GetScriptableSystemsContainer(game).Get(n"KineticOverride.KineticOverrideSystem") as KineticOverrideSystem;
  }

  private func OnAttach() -> Void {
    // Probe rule: the KO_Probe set plays while V stands within 4 metres.
    ArrayPush(this.rules, KORule.Create(n"KO_Probe", 4.0, false));
  }

  public func Register(npc: ref<NPCPuppet>) -> Void {
    if !IsDefined(npc) {
      return;
    }
    let entry = new KOTracked();
    entry.npc = npc;
    let i = 0;
    while i < ArraySize(this.rules) {
      ArrayPush(entry.state, false);
      i += 1;
    }
    ArrayPush(this.tracked, entry);
    this.Schedule();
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

  public func Tick() -> Void {
    this.ticking = false;
    let game = this.GetGameInstance();
    let player: ref<GameObject> = GetPlayer(game);
    let hour = GameTime.Hours(GameInstance.GetTimeSystem(game).GetGameTime());
    let i = ArraySize(this.tracked) - 1;
    while i >= 0 {
      let entry = this.tracked[i];
      let npc: ref<NPCPuppet> = entry.npc;
      if !IsDefined(npc) {
        ArrayErase(this.tracked, i);
      } else {
        let j = 0;
        while j < ArraySize(this.rules) {
          let on = this.rules[j].Matches(npc, player, hour);
          if NotEquals(on, entry.state[j]) {
            entry.state[j] = on;
            AnimationControllerComponent.SetAnimWrapperWeight(npc, this.rules[j].switchName, on ? 1.0 : 0.0);
          }
          j += 1;
        }
      }
      i -= 1;
    }
    if ArraySize(this.tracked) > 0 {
      this.Schedule();
    }
  }
}

@wrapMethod(ScriptedPuppet)
protected cb func OnGameAttached() -> Bool {
  let result = wrappedMethod();
  let npc = this as NPCPuppet;
  if IsDefined(npc) {
    let system = KineticOverrideSystem.Get(this.GetGame());
    if IsDefined(system) {
      system.Register(npc);
    }
  }
  return result;
}

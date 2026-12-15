-- Anim Replacer probe v4 (Milestone 1). Open the CET overlay to use the window.
-- The mod REMEMBERS the last NPC that passed under the crosshair (also while the
-- overlay is closed) and writes who it was to the CET log by itself.
-- Buttons act on that remembered NPC, so there is no need to click quickly.

local open = false
local log = {}
local lastTarget = nil
local lastLabel = 'nobody yet'
local lastKey = nil
local tick = 0
local vLogged = false
local vState = ''
local nState = ' nobody yet'
local nKey = nil

local function say(msg)
    print('[OARProbe] ' .. msg)
    table.insert(log, 1, msg)
    if #log > 8 then table.remove(log) end
end

local function lookedAt()
    local player = Game.GetPlayer()
    if not player then return nil end
    local ok, obj = pcall(function()
        return Game.GetTargetingSystem():GetLookAtObject(player, false, false)
    end)
    if ok and obj then return obj end
    return nil
end

local function describe(o)
    local rec, app, cls = 'n/a', 'n/a', 'n/a'
    pcall(function() cls = NameToString(o:GetClassName()) end)
    pcall(function() rec = TDBID.ToStringDEBUG(o:GetRecordID()) end)
    pcall(function() app = NameToString(o:GetCurrentAppearanceName()) end)
    return cls, rec, app
end

-- What animation sets did the game really load on this character's root component?
local function dumpSets(o)
    local ok, res = pcall(function()
        local comp = o:FindComponentByName(CName.new('root'))
        if not comp then return 'no root component' end
        local gp = comp.animations.gameplay
        local prios = {}
        for i = 1, #gp do
            local p = '?'
            pcall(function() p = tostring(gp[i].priority) end)
            local v = ''
            pcall(function()
                local names = gp[i].variableNames
                for j = 1, #names do v = v .. '+' .. NameToString(names[j]) end
            end)
            table.insert(prios, p .. v)
        end
        return string.format('root sets=%d : %s', #gp, table.concat(prios, ' '))
    end)
    return ok and res or ('set dump failed: ' .. tostring(res))
end

local function remember(o)
    local cls, rec, app = describe(o)
    if cls ~= 'NPCPuppet' then return end
    local key = app
    pcall(function() key = app .. '#' .. tostring(o:GetEntityID().hash) end)
    lastTarget = o
    lastLabel = app
    if key ~= lastKey then
        lastKey = key
        print(string.format('[OARProbe] SEEN %s | record %s | appearance %s', cls, tostring(rec), tostring(app)))
        print('[OARProbe] SETS ' .. app .. ' ' .. dumpSets(o))
    end
end

local function setSwitch(obj, name, weight, who)
    if not obj then say('No ' .. who .. ' remembered yet. Look at an NPC first.') return end
    local ok, err = pcall(function()
        AnimationControllerComponent.SetAnimWrapperWeight(obj, CName.new(name), weight)
    end)
    if ok then
        say(string.format('%s (%s): %s = %.0f', who, who == 'V' and 'player' or lastLabel, name, weight))
    else
        say('Call failed: ' .. tostring(err))
    end
end

local function npcButtons(name, label)
    if ImGui.Button(label .. ' ON##' .. name) then setSwitch(lastTarget, name, 1.0, 'NPC') end
    ImGui.SameLine()
    if ImGui.Button(label .. ' OFF##' .. name) then setSwitch(lastTarget, name, 0.0, 'NPC') end
end

-- Spawn a test NPC two metres in front of V (CET's own spawner, no other mod needed).
local spawned = {}
local pending = {}
local spawnList = {
    { 'Junkie woman (rule: V within 4 m)',     'ep1\\characters\\entities\\citizen\\citizen__ep1_junkie_wa.ent',   'Character.JunkieFemale' },
    { 'Homeless woman (rule: V within 4 m)',   'ep1\\characters\\entities\\citizen\\citizen__ep1_homeless_wa.ent', 'Character.HomelessFemale' },
    { 'Creole woman (rule: half of them)',       'ep1\\characters\\entities\\citizen\\citizen__ep1_creole_wa.ent',   'Character.CreoleWoman' },
    { 'Lowlife woman (rule: V 4 to 10 m away)', 'ep1\\characters\\entities\\citizen\\citizen__ep1_lowlife_wa.ent',  'Character.LowlifeWoman' },
}

-- Men for the Night City Moods example pack. Each has a list of record names to try,
-- because the game names them unevenly; the first one that exists is used.
local menList = {
    { 'Lowlife man', 'ep1\\characters\\entities\\citizen\\citizen__ep1_lowlife_ma.ent', { 'Character.LowlifeMan', 'Character.LowlifeMale', 'Character.LowlifeWoman' } },
    { 'Junkie man',  'ep1\\characters\\entities\\citizen\\citizen__ep1_junkie_ma.ent',  { 'Character.JunkieMale', 'Character.JunkieMan', 'Character.JunkieFemale' } },
    { 'Creole man',  'ep1\\characters\\entities\\citizen\\citizen__ep1_creole_ma.ent',  { 'Character.CreoleMan', 'Character.CreoleMale', 'Character.CreoleWoman' } },
}

local function pickRecord(names)
    for _, n in ipairs(names) do
        local exists = false
        pcall(function() exists = TweakDB:GetRecord(n) ~= nil end)
        if exists then return n end
    end
    return names[#names]
end

-- Gang fighters, for combat rules. The record decides weapon and behaviour, and the
-- game has hundreds with uneven names, so the first click looks one up by words in
-- its name. Falls back to a civilian record (the body then carries no weapon).
-- Everything sits in one table so the draw function gains a single upvalue.
local gang = { names = nil, calmOn = true }
gang.list = {
    { 'Tyger Claws man',  'ep1\\characters\\entities\\gang\\gang__ep1_tyger_ma.ent',      { 'tyger_claws', 'ranged', '_ma' }, 'Character.LowlifeMan' },
    { 'Maelstrom man',    'ep1\\characters\\entities\\gang\\gang__ep1_maelstrom_ma.ent',  { 'maelstrom', 'ranged', '_ma' },   'Character.LowlifeMan' },
    { 'Valentinos man',   'ep1\\characters\\entities\\gang\\gang__ep1_valentinos_ma.ent', { 'valentinos', 'ranged', '_ma' },  'Character.LowlifeMan' },
    { 'Tyger katana man', 'ep1\\characters\\entities\\gang\\gang__ep1_tyger_ma.ent',      { 'tyger_claws', 'katana', '_ma' }, 'Character.LowlifeMan' },
}
function gang.find(words, fallback)
    local recordNames = gang.names   -- every character record name, read once
    if not recordNames then
        recordNames = {}
        gang.names = recordNames
        pcall(function()
            for _, rec in ipairs(TweakDB:GetRecords('gamedataCharacter_Record')) do
                local name = TDBID.ToStringDEBUG(rec:GetID())
                if name and #name > 0 then table.insert(recordNames, name) end
            end
        end)
        table.sort(recordNames)
        print('[OARProbe] character records read: ' .. #recordNames)
    end
    -- second pass: melee fighters are often named ..._ma_rare or ..._ma_elite
    for pass = 1, 2 do
    for _, name in ipairs(recordNames) do
        local low, all = name:lower(), true
        for _, w in ipairs(words) do if not low:find(w, 1, true) then all = false end end
        -- skip quest-only and special variants: plain street fighters behave most normally
        -- the name must END in _ma: a bare '_ma' also matches '_maelstrom' on a woman's record
        local ending = low:sub(-3) == '_ma' or (pass == 2 and (low:sub(-8) == '_ma_rare' or low:sub(-9) == '_ma_elite'))
        if all and ending and not low:find('boss', 1, true) and not low:find('_q%d') and not low:find('sq%d') and not low:find('mq%d') then
            return name
        end
    end
    end
    return fallback
end

-- Calm mode: spawned NPCs are made friendly to V, so a fighter can be watched and
-- hurt with the buttons without a gunfight.
function gang.calm(ent)
    local agent = ent:GetAttitudeAgent()
    local mine = Game.GetPlayer():GetAttitudeAgent()
    agent:SetAttitudeGroup(CName.new('player'))
    agent:SetAttitudeTowards(mine, EAIAttitude.AIA_Friendly)
end

local function setHour(h)
    local ok, err = pcall(function() Game.GetTimeSystem():SetGameTimeByHMS(h, 0, 0) end)
    say(ok and string.format('Game time set to %02d:00', h) or ('Set time failed: ' .. tostring(err)))
end

local function setWeather(name)
    local ok, err = pcall(function() Game.GetWeatherSystem():SetWeather(CName.new(name), 0.0, 9) end)
    say(ok and ('Weather set to ' .. name) or ('Set weather failed: ' .. tostring(err)))
end

local function ruleStatus()
    local ok, res = pcall(function()
        local sys = Game.GetScriptableSystemsContainer():Get(CName.new('KineticOverride.KineticOverrideSystem'))
        return sys:Describe()
    end)
    local msg = ok and ('Rules: ' .. tostring(res)) or ('Rule status failed: ' .. tostring(res))
    print('[OARProbe] ' .. msg)
    say(msg)
end

-- One weapon of each common type, for testing "weapon <type>" rules on a fresh save.
local testWeapons = {
    'Items.Preset_Lexington_Default',   -- handgun
    'Items.Preset_Overture_Default',    -- revolver
    'Items.Preset_Copperhead_Default',  -- assault rifle
    'Items.Preset_Carnage_Default',     -- shotgun
    'Items.Preset_Saratoga_Default',    -- submachine gun
    'Items.Preset_Nekomata_Default',    -- sniper rifle
    'Items.Preset_Achilles_Default',    -- precision rifle
    'Items.Preset_Katana_Default',      -- katana
    'Items.Preset_Knife_Default',       -- knife
    'Items.Preset_Baseball_Bat_Default' -- two-handed club
}

local function giveWeapons()
    local given, missing = 0, {}
    for _, id in ipairs(testWeapons) do
        local exists = false
        pcall(function() exists = TweakDB:GetRecord(id) ~= nil end)
        if exists and pcall(function() Game.AddToInventory(id, 1) end) then
            given = given + 1
        else
            table.insert(missing, id)
        end
    end
    local msg = string.format('Gave %d test weapons.', given)
    if #missing > 0 then msg = msg .. ' Not found: ' .. table.concat(missing, ', ') end
    print('[OARProbe] ' .. msg)
    say(msg)
end

local function spawnNpc(label, path, record, side)
    side = side or 0.0
    local ok, err = pcall(function()
        local pl = Game.GetPlayer()
        local pos = pl:GetWorldPosition()
        local fwd = pl:GetWorldForward()
        local t = WorldTransform.new()
        -- two metres ahead, and "side" metres to the right so a group does not stack
        t:SetPosition(Vector4.new(pos.x + fwd.x * 2.0 + fwd.y * side, pos.y + fwd.y * 2.0 - fwd.x * side, pos.z, 1.0))
        t:SetOrientation(pl:GetWorldOrientation())
        local id = exEntitySpawner.Spawn(path, t, 'random', TweakDBID.new(record))
        table.insert(spawned, id)
        table.insert(pending, { id = id, label = label, tries = 0 })
    end)
    say(ok and ('Spawn requested: ' .. label) or ('Spawn failed: ' .. tostring(err)))
end

-- Six men in a row (two of each kind), for rules that pick a share of characters.
local function spawnMen()
    local n = 0
    for round = 1, 2 do
        for _, m in ipairs(menList) do
            spawnNpc(m[1], m[2], pickRecord(m[3]), (n - 2.5) * 1.2)
            n = n + 1
        end
    end
end

-- Set the health of every spawned NPC, in percent, to test "health < N" rules without a fight.
local function setSpawnedHealth(percent)
    local done = 0
    for _, id in ipairs(spawned) do
        pcall(function()
            local ent = Game.FindEntityByID(id)
            if ent then
                Game.GetStatPoolsSystem():RequestSettingStatPoolValue(ent:GetEntityID(), gamedataStatPoolType.Health, percent, nil, true)
                done = done + 1
            end
        end)
    end
    local msg = string.format('Health set to %d percent on %d spawned NPCs.', percent, done)
    print('[OARProbe] ' .. msg)
    say(msg)
end

-- Make the spawned NPCs walk: they pace between where V stood when the button was
-- pressed and a point 14 m ahead, turning round every 14 seconds, until stopped.
local patrol = { on = false, a = nil, b = nil, toB = true, nextAt = 0 }

local function sendWalk(ent, pos, n)
    -- spread the group sideways a little so they do not all aim at one spot
    local side = ((n % 6) - 2.5) * 1.0
    local wp = NewObject('WorldPosition')
    wp:SetVector4(wp, Vector4.new(pos.x + patrol.sx * side, pos.y + patrol.sy * side, pos.z, 1.0))
    local spec = NewObject('AIPositionSpec')
    spec:SetWorldPosition(spec, wp)
    local cmd = NewObject('handle:AIMoveToCommand')
    cmd.movementTarget = spec
    cmd.rotateEntityTowardsFacingTarget = false
    cmd.ignoreNavigation = false
    cmd.desiredDistanceFromTarget = 1
    cmd.movementType = 'Walk'
    cmd.finishWhenDestinationReached = true
    ent:GetAIControllerComponent():SendCommand(cmd)
end

local function patrolStep()
    -- One end is where V stood when the button was pressed, the other is wherever V
    -- stands now. Both are spots V has stood on, so they are on walkable ground.
    local target = patrol.a
    if patrol.toB then
        local pos = Game.GetPlayer():GetWorldPosition()
        target = Vector4.new(pos.x, pos.y, pos.z, 1.0)
    end
    local sent, failed, lastErr = 0, 0, nil
    for n, id in ipairs(spawned) do
        local ok, err = pcall(function()
            local ent = Game.FindEntityByID(id)
            if ent then sendWalk(ent, target, n - 1) end
        end)
        if ok then sent = sent + 1 else failed = failed + 1; lastErr = err end
    end
    patrol.toB = not patrol.toB
    patrol.nextAt = os.clock() + 14
    local msg = string.format('Walk order sent to %d spawned NPCs (%d failed).', sent, failed)
    if lastErr then msg = msg .. ' Error: ' .. tostring(lastErr) end
    print('[OARProbe] ' .. msg)
    say(msg)
end

local function patrolStart()
    local ok, err = pcall(function()
        local pl = Game.GetPlayer()
        local pos = pl:GetWorldPosition()
        local fwd = pl:GetWorldForward()
        patrol.a = Vector4.new(pos.x, pos.y, pos.z, 1.0)
        patrol.sx, patrol.sy = fwd.y, -fwd.x
        patrol.toB = false
        patrol.on = true
    end)
    if ok then patrolStep() else say('Walk start failed: ' .. tostring(err)) end
end

-- Fighters are spawned through Codeware's DynamicEntitySystem from their record alone,
-- the way the game spawns them: seen in game, the simple spawner above gives a fighter
-- who draws his gun and enters combat but never attacks.
gang.teams = { {}, {} }

function gang.spawn(label, entry, ahead, side, team)
    local record = gang.find(entry[3], entry[4])
    print('[OARProbe] GANG record for ' .. label .. ': ' .. record)
    local ok, err = pcall(function()
        local pl = Game.GetPlayer()
        local pos = pl:GetWorldPosition()
        local fwd = pl:GetWorldForward()
        local spec = DynamicEntitySpec.new()
        spec.recordID = TweakDBID.new(record)
        spec.appearanceName = CName.new('random')
        spec.position = Vector4.new(pos.x + fwd.x * ahead + fwd.y * side, pos.y + fwd.y * ahead - fwd.x * side, pos.z, 1.0)
        spec.orientation = pl:GetWorldOrientation()
        spec.persistState = false
        spec.persistSpawn = false
        local id = Game.GetDynamicEntitySystem():CreateEntity(spec)
        table.insert(spawned, id)
        table.insert(pending, { id = id, label = label, tries = 0, team = team })
    end)
    if ok then
        say('Spawn requested: ' .. label)
    else
        print('[OARProbe] GANG full spawn failed, using the simple one: ' .. tostring(err))
        spawnNpc(label, entry[2], record, side)
    end
end

-- A fighter in a team is friendly to V and hostile to everyone in the other team.
function gang.join(ent, team)
    local me = ent:GetAttitudeAgent()
    me:SetAttitudeTowards(Game.GetPlayer():GetAttitudeAgent(), EAIAttitude.AIA_Friendly)
    local foes = 0
    for _, id in ipairs(gang.teams[3 - team]) do
        local foe = Game.FindEntityByID(id)
        if foe then
            local theirs = foe:GetAttitudeAgent()
            me:SetAttitudeTowards(theirs, EAIAttitude.AIA_Hostile)
            theirs:SetAttitudeTowards(me, EAIAttitude.AIA_Hostile)
            -- Hostility alone left both teams standing (seen in game): they only fought
            -- once shots were fired nearby. Hand each one the other as a known threat.
            pcall(function()
                TargetTrackingExtension.InjectThreat(ent, foe)
                TargetTrackingExtension.InjectThreat(foe, ent)
                NPCPuppet.ChangeHighLevelState(ent, gamedataNPCHighLevelState.Combat)
                NPCPuppet.ChangeHighLevelState(foe, gamedataNPCHighLevelState.Combat)
            end)
            foes = foes + 1
        end
    end
    table.insert(gang.teams[team], ent:GetEntityID())
    return foes
end

function gang.fight()
    gang.teams = { {}, {} }
    -- Kept close to V's line of sight: at 5 m and more to the side, one team landed
    -- inside a building. Tygers near, Maelstrom further down the same line.
    gang.spawn('Tyger Claws man', gang.list[1], 4.0, -1.5, 1)
    gang.spawn('Tyger Claws man', gang.list[1], 4.0, 1.5, 1)
    gang.spawn('Maelstrom man', gang.list[2], 12.0, -1.5, 2)
    gang.spawn('Maelstrom man', gang.list[2], 12.0, 1.5, 2)
end

function gang.draw()
    ImGui.Text('Gang fighters (for combat rules):')
    for i, g in ipairs(gang.list) do
        if i > 1 then ImGui.SameLine() end
        if ImGui.Button('Spawn ' .. g[1]) then gang.spawn(g[1], g, 3.0, 0.0, nil) end
    end
    if ImGui.Button('Gang fight: 2 Tyger Claws against 2 Maelstrom (friendly to V)') then gang.fight() end
    local calmNow = ImGui.Checkbox('Calm mode: spawned NPCs are friendly to V', gang.calmOn)
    if calmNow ~= nil then gang.calmOn = calmNow end
    if ImGui.Button('Calm every spawned NPC now') then
        local done = 0
        for _, id in ipairs(spawned) do
            if pcall(function() gang.calm(Game.FindEntityByID(id)) end) then done = done + 1 end
        end
        say(string.format('Made %d spawned NPCs friendly to V.', done))
    end
    -- The tick only acts when an NPC spawns; this undoes calm on the ones already there.
    ImGui.SameLine()
    if ImGui.Button('Make them hostile to V') then
        local done = 0
        for _, id in ipairs(spawned) do
            if pcall(function()
                local agent = Game.FindEntityByID(id):GetAttitudeAgent()
                agent:SetAttitudeGroup(CName.new('hostile'))
                agent:SetAttitudeTowards(Game.GetPlayer():GetAttitudeAgent(), EAIAttitude.AIA_Hostile)
            end) then done = done + 1 end
        end
        say(string.format('Made %d spawned NPCs hostile to V.', done))
    end
    -- Play on demand: force a rule's switch on every spawned NPC, whatever its conditions
    -- say. The engine only sets a switch when a rule's answer changes, so this holds
    -- until that rule next flips for the NPC.
    ImGui.Text('Play on demand (every spawned NPC, conditions ignored):')
    if not gang.rules then gang.rulesRead() end
    for i, r in ipairs(gang.rules) do
        if ImGui.Button('Play ' .. r[1] .. '##play' .. i) then gang.play(r[1], r[2], 1.0) end
        ImGui.SameLine()
        if ImGui.Button('Stop##play' .. i) then gang.play(r[1], r[2], 0.0) end
    end
    if ImGui.Button('Refresh the play list') then gang.rulesRead() end
    gang.stageDraw()
end

function gang.rulesRead()
    gang.rules = {}
    pcall(function()
        local sys = Game.GetScriptableSystemsContainer():Get(CName.new('KineticOverride.KineticOverrideSystem'))
        for i = 0, sys:RuleCount() - 1 do
            if not sys:RuleForPlayer(i) then
                table.insert(gang.rules, { tostring(sys:RuleName(i)), tostring(sys:RuleSwitch(i)) })
            end
        end
    end)
end

function gang.play(rule, switch, weight)
    local done = 0
    for _, id in ipairs(spawned) do
        if pcall(function()
            AnimationControllerComponent.SetAnimWrapperWeight(Game.FindEntityByID(id), CName.new(switch), weight)
        end) then done = done + 1 end
    end
    print(string.format('[OARProbe] PLAY %s switch %s weight %.0f on %d spawned', rule, switch, weight, done))
    say(string.format('%s %s on %d spawned NPCs.', weight > 0 and 'Playing' or 'Stopped', rule, done))
end

-- Stage: play ONE named clip on the spawned NPCs, no fight and no target. A small device
-- entity (src\make_stage_ent.py) carrying a workspot component is spawned on the NPC's
-- spot; the NPC is played "in" that device, then sent to the clip by name. The workspot
-- (src\make_workspot.py) has one looping sequence per clip.
-- Seen in game: a workspot component added to the NPC itself at run time has no place of
-- its own, and entering it sent the NPC to the world's origin. Hence the device.
gang.stage = {
    sets = {
        -- name, device with one sequence per clip, device with one sequence per whole combo
        { 'New',  'kinetic_override\\stage\\ko_stage_ours.ent', 'kinetic_override\\stage\\ko_stage_ours_c.ent' },   -- one-handed, as in Skyrim (the set fights use)
        { 'RoundTrip', 'kinetic_override\\stage\\ko_stage_old.ent',  'kinetic_override\\stage\\ko_stage_old_c.ent' },    -- the game's clips exported and imported again, unchanged
        { 'GameLen', 'kinetic_override\\stage\\ko_stage_arms.ent', 'kinetic_override\\stage\\ko_stage_arms_c.ent' },   -- as New, but every clip squeezed into the game clip's length
        { 'Game', 'kinetic_override\\stage\\ko_stage_game.ent', 'kinetic_override\\stage\\ko_stage_game_c.ent' },
    },
    slow = false,   -- quarter speed, to read the poses
    -- whole combos: the parts are sent one after another, each when the one before has run its length
    combos = {
        { 'combo 01', { 'melee_combo_01_p1', 'melee_combo_01_p2', 'melee_combo_01_p3', 'melee_combo_01_p3_recover' } },
        { 'combo 02', { 'melee_combo_02_p1', 'melee_combo_02_p2', 'melee_combo_02_p3', 'melee_combo_02_p3_recover' } },
        { 'combo close', { 'melee_combo_close_01_p1', 'melee_combo_close_01_p2', 'melee_combo_close_01_p3', 'melee_combo_close_01_p3_recover' } },
        { 'heavy 01', { 'melee_heavy_01_idle_to_attack', 'melee_heavy_01_hit_to_idle' } },
        { 'heavy 02', { 'melee_heavy_02_idle_to_attack', 'melee_heavy_02_hit_to_idle' } },
    },
    later = {},
    -- lengths of the game's clips: when a clip has run its length the NPC is sent back to the idle, so a
    -- clip never loops (a loop snaps from its last pose to its first, and motion blur smears the limbs)
    lens = {
        melee_combo_01_p1 = 0.53, melee_combo_01_p2 = 0.60, melee_combo_01_p3 = 0.57,
        melee_combo_02_p1 = 0.57, melee_combo_02_p2 = 0.70, melee_combo_02_p3 = 0.97,
        melee_combo_close_01_p1 = 0.60, melee_combo_close_01_p2 = 0.77, melee_combo_close_01_p3 = 0.63,
        melee_combo_infinite_attack_01 = 0.73, melee_combo_infinite_attack_02 = 1.30, melee_combo_infinite_attack_03 = 1.43,
        melee_combo_01_p1_from_idle = 0.80, melee_combo_02_p1_from_idle = 0.90,
        melee_combo_01_p3_recover = 1.00, melee_combo_02_p3_recover = 0.93, melee_combo_close_01_p3_recover = 1.23,
        melee_combo_01_p1_miss = 1.07, melee_combo_02_p1_miss = 1.10, melee_combo_close_01_p1_miss = 1.23,
        melee_combo_01_p3_miss = 1.10, melee_combo_02_p3_miss = 1.50, melee_combo_close_01_p3_miss = 1.27,
        melee_heavy_01_idle_to_attack = 0.90, melee_heavy_01_hit_to_idle = 1.10, melee_heavy_01_miss_to_idle = 1.10,
        melee_heavy_02_idle_to_attack = 1.30, melee_heavy_02_hit_to_idle = 0.87, melee_heavy_02_miss_to_idle = 0.87,
    },
    idle = 'idle_combat',
    instant = false,
    clips = {
        'melee_combo_01_p1', 'melee_combo_01_p2', 'melee_combo_01_p3',
        'melee_combo_02_p1', 'melee_combo_02_p2', 'melee_combo_02_p3',
        'melee_combo_close_01_p1', 'melee_combo_close_01_p2', 'melee_combo_close_01_p3',
        'melee_combo_infinite_attack_01', 'melee_combo_infinite_attack_02', 'melee_combo_infinite_attack_03',
        'melee_combo_01_p1_from_idle', 'melee_combo_02_p1_from_idle',
        'melee_combo_01_p3_recover', 'melee_combo_02_p3_recover', 'melee_combo_close_01_p3_recover',
        'melee_combo_01_p1_miss', 'melee_combo_02_p1_miss', 'melee_combo_close_01_p1_miss',
        'melee_combo_01_p3_miss', 'melee_combo_02_p3_miss', 'melee_combo_close_01_p3_miss',
        'melee_heavy_01_idle_to_attack', 'melee_heavy_01_hit_to_idle', 'melee_heavy_02_idle_to_attack', 'melee_heavy_02_hit_to_idle',
    },
    armed = {}, devices = {}, jobs = {}, current = {},
}

function gang.stageArm(ent, key)
    if gang.stage.armed[key] then return end
    gang.stage.armed[key] = true
    -- a calm fighter has not drawn his sword: put one in his hand so the swings can be read
    local okItem, errItem = pcall(function()
        local ts = Game.GetTransactionSystem()
        local item = ItemID.FromTDBID(TweakDBID.new('Items.Preset_Katana_Default'))
        if not ts:GetItemInSlot(ent, TweakDBID.new('AttachmentSlots.WeaponRight')) then
            ts:GiveItem(ent, item, 1)
            ts:AddItemToSlot(ent, TweakDBID.new('AttachmentSlots.WeaponRight'), item)
        end
    end)
    print('[OARProbe] STAGE katana in hand: ' .. (okItem and 'ok' or tostring(errItem)))
end

function gang.stageDevice(ent, key, setIndex)
    local slot = key .. '/' .. setIndex
    if gang.stage.devices[slot] then return gang.stage.devices[slot] end
    local spec = DynamicEntitySpec.new()
    local set = setIndex > 100 and gang.stage.sets[setIndex - 100] or gang.stage.sets[setIndex]
    spec.templatePath = ResRef.FromString(setIndex > 100 and set[3] or set[2])
    spec.position = ent:GetWorldPosition()
    spec.orientation = ent:GetWorldOrientation()
    spec.persistState = false
    spec.persistSpawn = false
    local id = Game.GetDynamicEntitySystem():CreateEntity(spec)
    gang.stage.devices[slot] = id
    print('[OARProbe] STAGE device asked for ' .. set[1] .. (setIndex > 100 and ' (whole combos)' or ''))
    return id
end

function gang.stagePlay(setIndex, clip, chain)
    local s = gang.stage.sets[setIndex]
    gang.stage.later = {}
    local n = 0
    for _, id in ipairs(spawned) do
        local ok, err = pcall(function()
            local ent = Game.FindEntityByID(id)
            if not ent then return end
            local key = tostring(id.hash)
            gang.stageArm(ent, key)
            -- a whole combo runs in its own device, where the game itself moves from part to part
            local devIndex = chain and setIndex + 100 or setIndex
            local dev = gang.stageDevice(ent, key, devIndex)
            table.insert(gang.stage.jobs, { ent = ent, key = key, dev = dev, setIndex = devIndex, set = s[1], clip = clip,
                tries = 0, started = false, pos = ent:GetWorldPosition(), chain = chain })
            n = n + 1
        end)
        if not ok then print('[OARProbe] STAGE play failed: ' .. tostring(err)) end
    end
    say(string.format('%s clip %s asked on %d spawned NPCs.', s[1], clip, n))
end

function gang.stageStop()
    local ws = Game.GetWorkspotSystem()
    for _, id in ipairs(spawned) do
        pcall(function() ws:StopNpcInWorkspot(Game.FindEntityByID(id)) end)
        gang.stage.current[tostring(id.hash)] = nil
    end
    gang.stage.jobs = {}
    gang.stage.later = {}
    say('Stage stopped.')
end

function gang.stageTick()
    local ws = Game.GetWorkspotSystem()
    for i = #gang.stage.later, 1, -1 do
        local l = gang.stage.later[i]
        if os.clock() >= l.at then
            table.remove(gang.stage.later, i)
            pcall(function()
                ws:SendJumpToAnimEnt(l.ent, CName.new(l.clips[l.n]), gang.stage.instant)
                print(string.format('[OARProbe] STAGE %s part %d: %s (instant %s)', l.set, l.n, l.clips[l.n], tostring(gang.stage.instant)))
            end)
            if l.clips[l.n + 1] then
                table.insert(gang.stage.later, { ent = l.ent, set = l.set, clips = l.clips, n = l.n + 1,
                    at = os.clock() + (gang.stage.lens[l.clips[l.n]] or 0.6) - 0.03 })
            end
        end
    end
    for i = #gang.stage.jobs, 1, -1 do
        local j = gang.stage.jobs[i]
        j.tries = j.tries + 1
        local done = false
        local okTick, errTick = pcall(function()
            if not j.started then
                local dev = Game.FindEntityByID(j.dev)
                if not dev then return end
                if gang.stage.current[j.key] ~= j.setIndex then
                    if gang.stage.current[j.key] then ws:StopNpcInWorkspot(j.ent) end
                    ws:PlayInDevice(dev, j.ent)
                    gang.stage.current[j.key] = j.setIndex
                    print(string.format('[OARProbe] STAGE %s: device there after %d ticks (%s), play asked', j.set, j.tries, tostring(dev:GetClassName())))
                end
                j.started = true
                j.tries = 0
            elseif ws:IsActorInWorkspot(j.ent) then
                -- start at once: a jump that is not instant waits until the clip in progress (the long
                -- idle loop) has ended, which looked like "nothing happens for a while"
                ws:SendJumpToAnimEnt(j.ent, CName.new(j.clip), true)
                local now = j.ent:GetWorldPosition()
                local far = math.sqrt((now.x - j.pos.x) ^ 2 + (now.y - j.pos.y) ^ 2 + (now.z - j.pos.z) ^ 2)
                print(string.format('[OARProbe] STAGE %s jump to %s after %d ticks, NPC moved %.1f m', j.set, j.clip, j.tries, far))
                -- the rest of the combo (if any), then back to the idle
                -- one timer only: back to the idle when the clip, or the whole combo, has had its time.
                -- The parts of a combo follow each other inside the game, not from here.
                local total = 0
                for _, c in ipairs(j.chain and j.chain[2] or { j.clip }) do total = total + (gang.stage.lens[c] or 0.6) end
                if j.chain then total = total + 0.6 else total = total - 0.03 end
                if j.set == 'New' then total = total + 1.0 end   -- its clips can be longer than the game's
                if gang.stage.slow then total = total * 4 end
                table.insert(gang.stage.later, { ent = j.ent, set = j.set, clips = { j.clip, gang.stage.idle }, n = 2,
                    at = os.clock() + total })
                done = true
            end
        end)
        if not okTick and j.tries < 3 then print('[OARProbe] STAGE tick error: ' .. tostring(errTick)) end
        if done then
            table.remove(gang.stage.jobs, i)
        elseif j.tries > 300 then
            print('[OARProbe] STAGE ' .. j.clip .. ': gave up (' .. (j.started and 'the NPC never entered the workspot' or 'the device never appeared') .. ')')
            say('Stage: gave up on ' .. j.clip .. ' (see log).')
            table.remove(gang.stage.jobs, i)
        end
    end
end

function gang.stageDraw()
    ImGui.Text('Play one clip (spawn a Tyger katana man with Calm mode ticked first):')
    if ImGui.Button('Stop the clip') then gang.stageStop() end
    ImGui.SameLine()
    gang.stage.instant = ImGui.Checkbox('Snap (no blend)', gang.stage.instant)
    ImGui.SameLine()
    local slow = ImGui.Checkbox('Slow motion', gang.stage.slow)
    if slow ~= gang.stage.slow then
        gang.stage.slow = slow
        -- the call's shape differs between game versions: try the known ones until one is accepted
        local ways = {
            function() local t = Game.GetTimeSystem()
                if slow then t:SetTimeDilation(CName.new('KOStage'), 0.25) else t:UnsetTimeDilation(CName.new('KOStage')) end end,
            function() local t = Game.GetTimeSystem()
                if slow then t:SetTimeDilation(CName.new('KOStage'), 0.25, 9999.0, CName.new('None'), CName.new('None'))
                else t:UnsetTimeDilation(CName.new('KOStage'), CName.new('None')) end end,
            function() Game.SetTimeDilation(slow and '0.25' or '0') end,
        }
        local how = 'no call shape accepted'
        for w, f in ipairs(ways) do
            local okSlow, errSlow = pcall(f)
            if okSlow then how = 'ok (way ' .. w .. ')' break end
            how = how .. ' | ' .. tostring(errSlow)
        end
        print('[OARProbe] STAGE slow motion ' .. tostring(slow) .. ': ' .. how)
    end
    ImGui.Text('New = one-handed conversion (used in fights), TwoHand = left hand on the hilt, RoundTrip = game clips re-imported')
    for c, combo in ipairs(gang.stage.combos) do
        for s, set in ipairs(gang.stage.sets) do
            if ImGui.Button(set[1] .. '##sc' .. c .. '_' .. s) then gang.stagePlay(s, combo[2][1], combo) end
            ImGui.SameLine()
        end
        ImGui.Text('WHOLE ' .. combo[1])
    end
    for i, clip in ipairs(gang.stage.clips) do
        for s, set in ipairs(gang.stage.sets) do
            if ImGui.Button(set[1] .. '##st' .. i .. '_' .. s) then gang.stagePlay(s, clip) end
            ImGui.SameLine()
        end
        ImGui.Text(clip)
    end
end

local function checkPending()
    for i = #pending, 1, -1 do
        local p = pending[i]
        p.tries = p.tries + 1
        local ent = nil
        pcall(function() ent = Game.FindEntityByID(p.id) end)
        if ent then
            local cls, rec, app = describe(ent)
            print(string.format('[OARProbe] SPAWNED %s | %s | record %s | appearance %s', p.label, cls, tostring(rec), tostring(app)))
            print('[OARProbe] SPAWNSETS ' .. p.label .. ' ' .. dumpSets(ent))
            if p.team then
                local okJoin, foes = pcall(gang.join, ent, p.team)
                print('[OARProbe] TEAM ' .. p.team .. ' ' .. p.label .. ': ' .. (okJoin and ('friendly to V, hostile to ' .. foes .. ' rivals') or ('failed: ' .. tostring(foes))))
            elseif gang.calmOn then
                local okCalm, errCalm = pcall(gang.calm, ent)
                print('[OARProbe] CALM ' .. p.label .. ': ' .. (okCalm and 'friendly to V' or ('failed: ' .. tostring(errCalm))))
            end
            lastTarget = ent
            lastLabel = p.label .. ' (spawned)'
            say(p.label .. ' spawned and logged.')
            table.remove(pending, i)
        elseif p.tries > 100 then
            say(p.label .. ' did not appear.')
            table.remove(pending, i)
        end
    end
end

-- Animation log, first probe. The game has no call that names the clip being played,
-- but GetAnimationDuration(name) answers for the clip the character would get under
-- that name. If the answer changes when a switch flips, the length tells which set
-- is supplying each clip right now (drunk walk_0 is 7.17 s, the normal one 3.10 s).
-- The last two are weapon handling clips: they tell a fighter's action set apart.
local clipNames = { 'idle_stand', 'walk_0', 'idle_to_walk_0', 'walk_to_idle_0', 'walk_0_up_stairs', 'sprint_0', 'ovr_equip', 'ovr_sprint', 'ovr_idle', 'aim_ovr_idle', 'melee_combo_01_p1', 'melee_combo_01_p2', 'melee_combo_01_p3' }
local vClipNames = { 'fpp_idle_stand', 'fpp_walk_0', 'fpp_jog_0', 'fpp_sprint_0', 'fpp_crouch_idle' }
local nClips, nClipsKey, vClips, vClipsKey = '', '', '', ''

local function clipLengths(ent, names)
    local parts = {}
    local ctrl = ent:GetAnimationControllerComponent()
    if not ctrl then return ' no animation controller' end
    for _, n in ipairs(names) do
        local ok, d = pcall(function() return ctrl:GetAnimationDuration(CName.new(n)) end)
        table.insert(parts, n .. ' ' .. (ok and string.format('%.2f', d) or 'err'))
    end
    return ' ' .. table.concat(parts, ', ')
end

-- Animation log. Shown only while the setting KineticOverride.animLog is true.
-- clipindex.lua (made by src\make_clip_index.py from local game files) maps a set to
-- its clip lengths, so a clip's length on a character names the set supplying it.
local animLogOn = false
local clipIndex = nil
do
    local ok, idx = pcall(require, 'clipindex')
    if ok and type(idx) == 'table' then clipIndex = idx end
end
local animLines = {}      -- current table for the remembered NPC
local animSource = {}     -- clip -> source text, to spot changes
local animFor = nil       -- label the table belongs to
local animHistory = {}    -- newest first
local animMove = ''
local lastPos, lastPosAt = nil, 0

local function readAnimLogSwitch()
    local ok, v = pcall(function() return TweakDB:GetFlat('KineticOverride.animLog') end)
    animLogOn = ok and v == true
end

-- All sets in the index whose clip of this name has this length, per rig.
local function candidates(clip, len)
    local found = {}
    if not clipIndex then return found end
    for set, e in pairs(clipIndex) do
        local d = e.clips[clip]
        if d and math.abs(d - len) < 0.015 then table.insert(found, { set = set, rig = e.rig }) end
    end
    return found
end

local function updateAnimLog(ent, label)
    local ctrl = ent:GetAnimationControllerComponent()
    if not ctrl then animLines = { 'no animation controller' } return end
    if label ~= animFor then animFor = label; animSource = {}; lastPos = nil; animMove = '' end
    -- how fast is it moving: tells which clip is most likely on screen
    local pos, now = ent:GetWorldPosition(), os.clock()
    local playing = nil
    if lastPos and now > lastPosAt then
        local dx, dy = pos.x - lastPos.x, pos.y - lastPos.y
        local speed = math.sqrt(dx * dx + dy * dy) / (now - lastPosAt)
        local what = 'standing'
        playing = 'idle_stand'
        if speed > 2.4 then what = 'running'; playing = 'sprint_0'
        elseif speed > 0.15 then what = 'walking'; playing = 'walk_0' end
        animMove = string.format('%s, %.1f m/s', what, speed)
    end
    lastPos, lastPosAt = pos, now
    -- lengths, and the sets that fit each one
    local per, rigVotes = {}, {}
    for _, n in ipairs(clipNames) do
        local ok, d = pcall(function() return ctrl:GetAnimationDuration(CName.new(n)) end)
        if ok and d and d > 0 then
            local c = candidates(n, d)
            per[n] = { len = d, cand = c }
            local seen = {}
            for _, x in ipairs(c) do
                if not seen[x.rig] then seen[x.rig] = true; rigVotes[x.rig] = (rigVotes[x.rig] or 0) + 1 end
            end
        end
    end
    -- the character's rig is the one most clips agree on; drop look-alikes from other rigs
    local rig, best = nil, 0
    for r, v in pairs(rigVotes) do if v > best then rig, best = r, v end end
    -- Several sets can share a length for one clip. A set that is the only fit for some
    -- other clip is certainly active, so where a clip is ambiguous prefer those sets.
    local namesPer, sure = {}, {}
    for n, p in pairs(per) do
        local names = {}
        for _, x in ipairs(p.cand) do if x.rig == rig then table.insert(names, x.set) end end
        namesPer[n] = names
        if #names == 1 then sure[names[1]] = true end
    end
    local lines = {}
    for _, n in ipairs(clipNames) do
        local p = per[n]
        local source = 'not on this character'
        if p then
            local names = namesPer[n]
            if #names > 1 then
                local kept = {}
                for _, s in ipairs(names) do if sure[s] then table.insert(kept, s) end end
                if #kept > 0 then names = kept end
            end
            table.sort(names)
            -- short names keep the window small: drop the common endings, show two at most
            local short = {}
            for i = 1, math.min(#names, 2) do
                short[i] = names[i]:gsub('_crowd_locomotion$', ''):gsub('_locomotion$', '')
            end
            source = #names > 0 and table.concat(short, ' / ') or 'unknown set'
            if #names > 2 then source = source .. string.format(' +%d', #names - 2) end
            source = string.format('%s %.2fs', source, p.len)
        end
        if animSource[n] and animSource[n] ~= source then
            print(string.format('[OARProbe] ANIMLOG %s %s: %s  ->  %s', label, n, animSource[n], source))
            table.insert(animHistory, 1, string.format('%s %s: %s -> %s', os.date('%H:%M:%S'), n, animSource[n], source))
            if #animHistory > 4 then table.remove(animHistory) end
        end
        animSource[n] = source
        table.insert(lines, string.format('%s%s: %s', n == playing and '> ' or '  ', n, source))
    end
    animLines = lines
end

-- Live condition editor. Reads the rules from the engine, lets you retype a rule's
-- conditions (separated by ";") and applies them at once. Changes last until the
-- game restarts; "Save" writes them as .yaml lines to paste into the pack.
local editor = { rules = {}, loaded = false, note = '' }

local function koSystem()
    return Game.GetScriptableSystemsContainer():Get(CName.new('KineticOverride.KineticOverrideSystem'))
end

-- Rules added in this session, by name: they need a full block when saved.
local addedRules = {}
local newRule = { name = 'MyPack.NewRule', switch = '', forPlayer = false, rank = 0, text = '', result = '' }

local function editorLoad()
    local ok, err = pcall(function()
        local sys = koSystem()
        local before = {}
        for _, r in ipairs(editor.rules) do before[r.name] = r end
        editor.rules = {}
        for i = 0, sys:RuleCount() - 1 do
            local text = tostring(sys:RuleConditions(i))
            local name = tostring(sys:RuleName(i))
            local rank = sys:RuleRank(i)
            local old = before[name]
            table.insert(editor.rules, {
                index = i, name = name, switch = tostring(sys:RuleSwitch(i)),
                forPlayer = sys:RuleForPlayer(i), text = text, rank = rank, result = '',
                -- keep the first values seen, so "edited" and Reset still refer to the pack's own
                original = old and old.original or text, originalRank = old and old.originalRank or rank,
                edited = old and old.edited or false,
            })
        end
        editor.loaded = true
    end)
    editor.note = ok and string.format('%d rules read.', #editor.rules) or ('Could not read rules: ' .. tostring(err))
end

local function editorApply(r)
    local ok, res = pcall(function()
        local sys = koSystem()
        local a = tostring(sys:SetRuleConditions(r.index, r.text))
        if a ~= 'ok' then return a end
        return tostring(sys:SetRuleRank(r.index, r.rank))
    end)
    r.result = ok and tostring(res) or ('failed: ' .. tostring(res))
    editor.touched = true
    if r.result == 'ok' then r.edited = r.text ~= r.original or r.rank ~= r.originalRank end
    print(string.format('[OARProbe] EDIT %s = [%s] rank %d : %s', r.name, r.text, r.rank, r.result))
end

local function editorAdd()
    local n = newRule
    local ok, res = pcall(function()
        return koSystem():AddRule(n.name, n.switch, n.forPlayer, n.rank, n.text)
    end)
    n.result = ok and tostring(res) or ('failed: ' .. tostring(res))
    editor.touched = true
    print(string.format('[OARProbe] ADD %s switch %s %s rank %d = [%s] : %s', n.name, n.switch, n.forPlayer and 'V' or 'NPCs', n.rank, n.text, n.result))
    if n.result == 'ok' then
        addedRules[n.name] = true
        editorLoad()
        n.result = 'added'
    end
end

-- "a; b" -> [ "a", "b" ]
local function yamlList(text)
    local items = {}
    for part in string.gmatch(text, '[^;]+') do
        local t = part:gsub('^%s+', ''):gsub('%s+$', '')
        if #t > 0 then table.insert(items, '"' .. t .. '"') end
    end
    return '[ ' .. table.concat(items, ', ') .. ' ]'
end

local function editorSave()
    local lines = { '# Kinetic Override: conditions edited in game on ' .. os.date('%Y-%m-%d %H:%M') .. '.',
                    '# Paste each line over the same line in the pack\'s rules .yaml.' }
    local n = 0
    for _, r in ipairs(editor.rules) do
        if addedRules[r.name] then
            -- a rule made in game: the whole block, plus its entry in the shared list
            table.insert(lines, '# New rule. Also add this under KineticOverride.rules / $value:')
            table.insert(lines, '#     - !append-once ' .. r.name)
            table.insert(lines, r.name .. '.switch: n"' .. r.switch .. '"')
            if r.forPlayer then table.insert(lines, r.name .. '.target: n"player"') end
            table.insert(lines, r.name .. '.when: ' .. yamlList(r.text))
            if r.rank > 0 then table.insert(lines, r.name .. '.rank: ' .. r.rank) end
            n = n + 1
        elseif r.edited then
            table.insert(lines, r.name .. '.when: ' .. yamlList(r.text))
            if r.rank ~= r.originalRank then table.insert(lines, r.name .. '.rank: ' .. r.rank) end
            n = n + 1
        end
    end
    -- The same edits in a form this tool reads back at the next start (saved-edits.lua).
    local data = { 'return {' }
    for _, r in ipairs(editor.rules) do
        if addedRules[r.name] or r.edited then
            table.insert(data, string.format('  { name = %q, switch = %q, forPlayer = %s, rank = %d, text = %q, added = %s },',
                r.name, r.switch, tostring(r.forPlayer), r.rank, r.text, tostring(addedRules[r.name] == true)))
        end
    end
    table.insert(data, '}')
    local ok, err = pcall(function()
        local f = assert(io.open('edited-rules.yaml', 'w'))
        f:write(table.concat(lines, '\n') .. '\n')
        f:close()
        f = assert(io.open('saved-edits.lua', 'w'))
        f:write(table.concat(data, '\n') .. '\n')
        f:close()
    end)
    for _, l in ipairs(lines) do print('[OARProbe] SAVE ' .. l) end
    if not ok then
        editor.note = 'Save failed (lines are in the CET log): ' .. tostring(err)
    elseif n == 0 then
        editor.note = 'Saved: no edits, so the next start uses the packs\' own rules.'
    else
        editor.note = string.format('%d edited rules saved. They load by themselves at the next start.', n)
    end
end

-- One string that changes whenever the engine's rules change, or the engine starts
-- over (loading a save makes a fresh engine with the packs' own rules).
local function engineSig()
    local sys = koSystem()
    local parts = {}
    for i = 0, sys:RuleCount() - 1 do
        table.insert(parts, tostring(sys:RuleName(i)) .. '|' .. tostring(sys:RuleConditions(i)) .. '|' .. tostring(sys:RuleRank(i)))
    end
    return table.concat(parts, '\n'), #parts
end

local function readSaved()
    local ok, data = pcall(dofile, 'saved-edits.lua')
    if ok and type(data) == 'table' then return data end
    -- second way in, in case dofile is not offered: read the text and run it
    ok, data = pcall(function()
        local f = assert(io.open('saved-edits.lua', 'r'))
        local text = f:read('*a')
        f:close()
        return assert((loadstring or load)(text))()
    end)
    if ok and type(data) == 'table' then return data end
    return {}
end

-- Called when the engine's rules are not what this tool last left there: first start,
-- or a fresh engine after loading a save. Reads the packs' rules as the defaults,
-- then puts the saved edits back.
local function editorSync()
    editor.rules = {}
    addedRules = {}
    editorLoad()
    local saved = readSaved()
    local applied, failed = 0, 0
    for _, s in ipairs(saved) do
        local target = nil
        for _, r in ipairs(editor.rules) do if r.name == s.name then target = r end end
        if target then
            target.text, target.rank = s.text, s.rank
            editorApply(target)
            if target.result == 'ok' then applied = applied + 1 else failed = failed + 1 end
        elseif s.added then
            local ok, res = pcall(function() return koSystem():AddRule(s.name, s.switch, s.forPlayer, s.rank, s.text) end)
            if ok and tostring(res) == 'ok' then applied = applied + 1 else failed = failed + 1 end
        end
    end
    -- re-read so added rules show up, then mark which ones were added
    if #saved > 0 then
        editorLoad()
        for _, s in ipairs(saved) do if s.added then addedRules[s.name] = true end end
        local msg = string.format('Saved rule edits loaded: %d applied, %d failed.', applied, failed)
        editor.note = msg
        say(msg)
    end
end

local function editorRemove(r)
    local ok, res = pcall(function() return koSystem():RemoveRule(r.index) end)
    local result = ok and tostring(res) or ('failed: ' .. tostring(res))
    editor.touched = true
    print(string.format('[OARProbe] REMOVE %s : %s', r.name, result))
    if result == 'ok' then
        addedRules[r.name] = nil
        editorLoad()
        editor.note = r.name .. ' removed.'
    else
        r.result = result
    end
end

-- Back to the packs' own rules: undo every edit and remove every added rule.
local function editorDefaults()
    for i = #editor.rules, 1, -1 do
        local r = editor.rules[i]
        if addedRules[r.name] then
            pcall(function() koSystem():RemoveRule(r.index) end)
            addedRules[r.name] = nil
        elseif r.edited then
            r.text, r.rank = r.original, r.originalRank
            editorApply(r)
        end
    end
    editorLoad()
    editor.touched = true
    editor.note = 'Defaults loaded. Press Save to make the next start use them too.'
end

local function drawEditor()
    if ImGui.Button('Read rules from the engine') then editorLoad() end
    ImGui.SameLine()
    if ImGui.Button('Save edits') then editorSave() end
    ImGui.SameLine()
    if ImGui.Button('Load defaults for all') then editorDefaults() end
    if editor.note ~= '' then ImGui.Text(editor.note) end
    ImGui.Text('Saved edits load by themselves at the next start, and are also written as .yaml lines for a pack.')
    ImGui.Text('Separate conditions with ";". Empty means always on.')
    ImGui.Text('Rank: higher wins, 0 is lowest. Of the rules that hold on a character, only the top rank stays on.')
    ImGui.Text('Equal rank: both stay on and the pack file\'s priority picks the set.')
    for _, r in ipairs(editor.rules) do
        ImGui.Text(string.format('%s  (switch %s, %s)%s', r.name, r.switch, r.forPlayer and 'V' or 'NPCs',
            addedRules[r.name] and '  [new]' or (r.edited and '  [edited]' or '')))
        ImGui.PushItemWidth(380)
        local text = ImGui.InputText('##cond' .. r.index, r.text, 256)
        ImGui.PopItemWidth()
        if text ~= nil then r.text = text end
        ImGui.SameLine()
        ImGui.PushItemWidth(90)
        local rank = ImGui.InputInt('rank##' .. r.index, r.rank)
        ImGui.PopItemWidth()
        if rank ~= nil then r.rank = math.max(0, rank) end
        ImGui.SameLine()
        if ImGui.Button('Apply##' .. r.index) then editorApply(r) end
        ImGui.SameLine()
        if addedRules[r.name] then
            if ImGui.Button('Remove##' .. r.index) then editorRemove(r) end
        elseif ImGui.Button('Load defaults##' .. r.index) then
            r.text = r.original; r.rank = r.originalRank; editorApply(r)
        end
        if r.result ~= '' then ImGui.SameLine(); ImGui.Text(r.result) end
    end
    ImGui.Separator()
    ImGui.Text('Add a rule. The switch must already exist on the characters (from a pack\'s .xl file).')
    local n = newRule
    ImGui.PushItemWidth(240)
    local name = ImGui.InputText('name##new', n.name, 128)
    if name ~= nil then n.name = name end
    ImGui.SameLine()
    local switch = ImGui.InputText('switch##new', n.switch, 128)
    if switch ~= nil then n.switch = switch end
    ImGui.PopItemWidth()
    -- one click fills in a switch that is already in use
    local seen = {}
    for _, r in ipairs(editor.rules) do
        if not seen[r.switch] then
            seen[r.switch] = true
            if ImGui.SmallButton(r.switch .. '##pick') then n.switch = r.switch end
            ImGui.SameLine()
        end
    end
    ImGui.Text('')
    ImGui.PushItemWidth(380)
    local cond = ImGui.InputText('when##new', n.text, 256)
    ImGui.PopItemWidth()
    if cond ~= nil then n.text = cond end
    ImGui.PushItemWidth(90)
    local nrank = ImGui.InputInt('rank##new', n.rank)
    ImGui.PopItemWidth()
    if nrank ~= nil then n.rank = math.max(0, nrank) end
    ImGui.SameLine()
    local forV = ImGui.Checkbox('about V##new', n.forPlayer)
    if forV ~= nil then n.forPlayer = forV end
    ImGui.SameLine()
    if ImGui.Button('Add rule') then editorAdd() end
    if n.result ~= '' then ImGui.SameLine(); ImGui.Text(n.result) end
end

registerForEvent('onOverlayOpen', function() open = true end)
registerForEvent('onOverlayClose', function() open = false end)

registerForEvent('onUpdate', function()
    tick = tick + 1
    if #gang.stage.later > 0 then pcall(gang.stageTick) end   -- combo parts need every frame
    if tick % 6 ~= 0 then return end
    if not vLogged and tick > 600 then
        local pl = Game.GetPlayer()
        if pl then
            vLogged = true
            print('[OARProbe] VSETS ' .. dumpSets(pl))
        end
    end
    if #pending > 0 then checkPending() end
    if #gang.stage.jobs > 0 then pcall(gang.stageTick) end
    if patrol.on and os.clock() >= patrol.nextAt then
        if #spawned == 0 then patrol.on = false else patrolStep() end
    end
    -- V's state as the rule engine sees it: shown on screen and logged on change,
    -- so it can be read while playing with the overlay closed.
    local okState, state = pcall(function()
        local sys = Game.GetScriptableSystemsContainer():Get(CName.new('KineticOverride.KineticOverrideSystem'))
        return sys:PlayerState()
    end)
    if okState and state and tostring(state) ~= vState then
        vState = tostring(state)
        print('[OARProbe] VSTATE' .. vState)
    end
    -- Same for the remembered NPC (last one under the crosshair or last spawned).
    if lastTarget then
        local okNpc, text = pcall(function()
            local sys = Game.GetScriptableSystemsContainer():Get(CName.new('KineticOverride.KineticOverrideSystem'))
            return sys:DescribeNpc(lastTarget)
        end)
        if okNpc and text then
            nState = tostring(text)
            -- Distance changes all the time: leave it out of the logged line.
            local key = lastLabel .. ':' .. nState:gsub(' dist %-?%d+', ''):gsub(' ticks %d+', '')
            if key ~= nKey then
                nKey = key
                print('[OARProbe] NSTATE ' .. key)
            end
        else
            nState = ' gone'
        end
    end
    -- Clip lengths, read twice a second, logged when they change.
    if tick % 30 == 0 then
        if lastTarget then
            local ok, text = pcall(clipLengths, lastTarget, clipNames)
            nClips = ok and text or ' gone'
            local key = lastLabel .. ':' .. nClips
            if key ~= nClipsKey then nClipsKey = key; print('[OARProbe] NCLIPS ' .. key) end
            if animLogOn then
                local okLog, errLog = pcall(updateAnimLog, lastTarget, lastLabel)
                if not okLog then animLines = { 'gone (' .. tostring(errLog):sub(1, 60) .. ')' } end
            end
        end
        if tick % 300 == 0 then readAnimLogSwitch() end
        -- Rule edits: if the engine's rules are not what this tool left there (first
        -- start, or a save was loaded), read the defaults and put saved edits back.
        if tick % 120 == 0 then
            pcall(function()
                local sig, count = engineSig()
                if editor.touched then
                    -- the change was made here, in the editor: that is the new known state
                    editor.sig, editor.touched = sig, false
                elseif count > 0 and sig ~= editor.sig then
                    editorSync()
                    editor.sig, editor.touched = engineSig(), false
                end
            end)
        end
        local okV, textV = pcall(function() return clipLengths(Game.GetPlayer(), vClipNames) end)
        if okV then
            vClips = textV
            if vClips ~= vClipsKey then vClipsKey = vClips; print('[OARProbe] VCLIPS' .. vClips) end
        end
    end
    local o = lookedAt()
    if o then pcall(remember, o) end
end)

registerForEvent('onDraw', function()
    -- Small always-visible readout, also while the overlay is closed.
    if vState ~= '' then
        ImGui.SetNextWindowPos(30, 300, ImGuiCond.FirstUseEver)
        ImGui.SetNextWindowBgAlpha(0.3)
        local flags = ImGuiWindowFlags.NoTitleBar + ImGuiWindowFlags.AlwaysAutoResize
            + ImGuiWindowFlags.NoFocusOnAppearing + ImGuiWindowFlags.NoNav
        if ImGui.Begin('Kinetic Override: V', true, flags) then
            ImGui.Text('Kinetic Override sees V:' .. vState)
            ImGui.Text('NPC (' .. lastLabel .. '):' .. nState)
            if vClips ~= '' then ImGui.Text('V clip lengths:' .. vClips) end
        end
        ImGui.End()
    end
    -- Animation log: its own always-visible window, only while the setting is on.
    if animLogOn then
        ImGui.SetNextWindowPos(30, 420, ImGuiCond.FirstUseEver)
        ImGui.SetNextWindowBgAlpha(0.3)
        local flags = ImGuiWindowFlags.NoTitleBar + ImGuiWindowFlags.AlwaysAutoResize
            + ImGuiWindowFlags.NoFocusOnAppearing + ImGuiWindowFlags.NoNav
        if ImGui.Begin('Kinetic Override: animation log', true, flags) then
            local who = lastLabel
            if #who > 28 then who = who:sub(1, 28) .. '..' end
            ImGui.Text('Anim log: ' .. who .. (animMove ~= '' and (' | ' .. animMove) or ''))
            if not clipIndex then ImGui.Text('(no clip index: lengths only)') end
            for _, line in ipairs(animLines) do ImGui.Text(line) end
            if #animHistory > 0 then
                ImGui.Separator()
                for _, line in ipairs(animHistory) do ImGui.Text(line) end
            end
        end
        ImGui.End()
    end
    if not open then return end
    if ImGui.Begin('Anim Replacer probe') then
        ImGui.Text('Spawn a test NPC in front of V:')
        for _, s in ipairs(spawnList) do
            if ImGui.Button('Spawn ' .. s[1]) then spawnNpc(s[1], s[2], s[3]) end
        end
        ImGui.Separator()
        gang.draw()
        ImGui.Separator()
        if ImGui.CollapsingHeader('Live condition editor') then drawEditor() end
        ImGui.Separator()
        ImGui.Text('Night City Moods pack:')
        if ImGui.Button('Spawn 6 men') then spawnMen() end
        ImGui.SameLine()
        if ImGui.Button('Hurt spawned (40%)') then setSpawnedHealth(40) end
        ImGui.SameLine()
        if ImGui.Button('Heal spawned') then setSpawnedHealth(100) end
        ImGui.Text('Press where you stand, then walk off: they pace between that spot and you.')
        if ImGui.Button('Spawned: walk back and forth') then patrolStart() end
        ImGui.SameLine()
        if ImGui.Button('Spawned: stop walking') then patrol.on = false; say('Walking stopped after the current leg.') end
        ImGui.Text('Force a mood on the remembered NPC, whatever the rules say:')
        npcButtons('KO_Moods_Drunk', 'Drunk')
        npcButtons('KO_Moods_Hurt', 'Hurt')
        npcButtons('KO_Moods_Rain', 'Rain')
        ImGui.Separator()
        if ImGui.Button('Remove spawned NPCs') then
            for _, id in ipairs(spawned) do pcall(function() exEntitySpawner.Despawn(Game.FindEntityByID(id)) end) end
            spawned = {}
            say('Spawned NPCs removed.')
        end
        ImGui.Separator()
        if ImGui.Button('Set time to noon') then setHour(12) end
        ImGui.SameLine()
        if ImGui.Button('Set time to 11 PM') then setHour(23) end
        if ImGui.Button('Weather: rain') then setWeather('24h_weather_rain') end
        ImGui.SameLine()
        if ImGui.Button('Weather: sunny') then setWeather('24h_weather_sunny') end
        if ImGui.Button('Show rule status') then ruleStatus() end
        if ImGui.Button('Give test weapons (one of each type)') then giveWeapons() end
        ImGui.Separator()
        ImGui.Text('Or just look at a woman for a moment, then open this window.')
        ImGui.Text('Remembered NPC: ' .. lastLabel)
        ImGui.Separator()
        ImGui.Text('Bend switch on the remembered NPC (should bend at the chest):')
        npcButtons('KO_Probe', 'Bend (NPC)')
        ImGui.Separator()
        ImGui.Text('V stands 35 cm high with fists up, not crouching (rule). Manual switch:')
        if ImGui.Button('V test ON') then setSwitch(Game.GetPlayer(), 'KO_VProbe', 1.0, 'V') end
        ImGui.SameLine()
        if ImGui.Button('V test OFF') then setSwitch(Game.GetPlayer(), 'KO_VProbe', 0.0, 'V') end
        ImGui.Separator()
        ImGui.Text('Game\'s own switch on the remembered NPC:')
        npcButtons('PurseLocomotion', 'Purse walk')
        ImGui.Separator()
        for _, line in ipairs(log) do ImGui.Text(line) end
    end
    ImGui.End()
end)

registerForEvent('onInit', function()
    readAnimLogSwitch()
    say('loaded v5, animation log ' .. (animLogOn and 'on' or 'off') .. ', clip index ' .. (clipIndex and 'found' or 'missing'))
end)

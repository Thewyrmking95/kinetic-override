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
    local target = patrol.toB and patrol.b or patrol.a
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
        patrol.a = Vector4.new(pos.x + fwd.x * 2.0, pos.y + fwd.y * 2.0, pos.z, 1.0)
        patrol.b = Vector4.new(pos.x + fwd.x * 16.0, pos.y + fwd.y * 16.0, pos.z, 1.0)
        patrol.sx, patrol.sy = fwd.y, -fwd.x
        patrol.toB = true
        patrol.on = true
    end)
    if ok then patrolStep() else say('Walk start failed: ' .. tostring(err)) end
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
local clipNames = { 'idle_stand', 'walk_0', 'idle_to_walk_0', 'walk_to_idle_0', 'walk_0_up_stairs', 'sprint_0' }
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

registerForEvent('onOverlayOpen', function() open = true end)
registerForEvent('onOverlayClose', function() open = false end)

registerForEvent('onUpdate', function()
    tick = tick + 1
    if tick % 6 ~= 0 then return end
    if not vLogged and tick > 600 then
        local pl = Game.GetPlayer()
        if pl then
            vLogged = true
            print('[OARProbe] VSETS ' .. dumpSets(pl))
        end
    end
    if #pending > 0 then checkPending() end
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
        local flags = ImGuiWindowFlags.NoTitleBar + ImGuiWindowFlags.AlwaysAutoResize
            + ImGuiWindowFlags.NoFocusOnAppearing + ImGuiWindowFlags.NoNav
        if ImGui.Begin('Kinetic Override: V', true, flags) then
            ImGui.Text('Kinetic Override sees V:' .. vState)
            ImGui.Text('NPC (' .. lastLabel .. '):' .. nState)
            if vClips ~= '' then ImGui.Text('V clip lengths:' .. vClips) end
            if nClips ~= '' then ImGui.Text('NPC clip lengths:' .. nClips) end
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
        ImGui.Text('Night City Moods pack:')
        if ImGui.Button('Spawn 6 men') then spawnMen() end
        ImGui.SameLine()
        if ImGui.Button('Hurt spawned (40%)') then setSpawnedHealth(40) end
        ImGui.SameLine()
        if ImGui.Button('Heal spawned') then setSpawnedHealth(100) end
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

registerForEvent('onInit', function() say('loaded v4') end)

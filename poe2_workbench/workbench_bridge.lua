-- PoE2 Nexus Character Workbench — Standalone Headless LuaJIT Bridge
-- Powered by Path of Building Community (PoE2) — MIT License.
-- Zero game memory access; operates strictly on local build XML files.

local pobDir = _POB_DIR or "."
local userDir = _POB_USER_DIR or pobDir

local callbackTable = { }
local mainObject

local function runCallback(name, ...)
	if callbackTable[name] then
		return callbackTable[name](...)
	elseif mainObject and mainObject[name] then
		return mainObject[name](mainObject, ...)
	end
end

function SetCallback(name, func) callbackTable[name] = func end
function GetCallback(name) return callbackTable[name] end
function SetMainObject(obj) mainObject = obj end

local imageHandleClass = { }
imageHandleClass.__index = imageHandleClass
function NewImageHandle() return setmetatable({ }, imageHandleClass) end
function imageHandleClass:Load(fileName, ...) self.valid = true end
function imageHandleClass:Unload() self.valid = false end
function imageHandleClass:IsValid() return self.valid end
function imageHandleClass:SetLoadingPriority(pri) end
function imageHandleClass:ImageSize() return 1, 1 end

function RenderInit(...) end
function GetScreenSize() return 1920, 1080 end
function GetScreenScale() return 1.0 end
function GetDPIScaleOverridePercent() return 0 end
function SetDPIScaleOverridePercent(scale) end
function SetClearColor(r, g, b, a) end
function SetDrawLayer(layer, subLayer) end
function SetViewport(x, y, width, height) end
function SetDrawColor(r, g, b, a) end
function DrawImage(...) end
function DrawImageQuad(...) end
function DrawString(...) end
function DrawStringWidth(height, font, text) return #(text or "") * 7 end
function DrawStringCursorIndex(...) return 0 end
function StripEscapes(text)
	if not text then return "" end
	return (text:gsub("%^%d", ""):gsub("%^x%x%x%x%x%x%x", ""))
end
function GetAsyncCount() return 0 end
function SetWindowTitle(title) end
function GetCursorPos() return 0, 0 end
function SetCursorPos(x, y) end
function ShowCursor(doShow) end
function IsKeyDown(keyName) return false end
function Copy(text) end
function Paste() return "" end
function GetTime() return math.floor(os.clock() * 1000) end
function GetScriptPath() return pobDir end
function GetRuntimePath() return pobDir end
function GetUserPath() return userDir end
function MakeDir(path) end
function RemoveDir(path) end
function SetWorkDir(path) end
function GetWorkDir() return pobDir end
function LaunchSubScript(...) end
function AbortSubScript(ssID) end
function IsSubScriptRunning(ssID) return false end
function LoadModule(fileName, ...)
	if not fileName:match("%.lua$") then fileName = fileName .. ".lua" end
	local func, err = loadfile(fileName)
	if not func then func, err = loadfile(pobDir .. "/" .. fileName) end
	if func then return func(...) end
	error("LoadModule() error loading '" .. fileName .. "': " .. tostring(err))
end
function PLoadModule(fileName, ...)
	if not fileName:match("%.lua$") then fileName = fileName .. ".lua" end
	local func, err = loadfile(fileName)
	if not func then func, err = loadfile(pobDir .. "/" .. fileName) end
	if func then return PCall(func, ...) end
	return "PLoadModule() error loading '" .. fileName .. "': " .. tostring(err)
end
function PCall(func, ...)
	local ret = { pcall(func, ...) }
	if ret[1] then
		table.remove(ret, 1)
		return nil, unpack(ret)
	end
	return ret[2]
end
function ConPrintf(...) end
function ConPrintTable(...) end
function ConExecute(...) end
function ConClear() end
function SpawnProcess(...) end
function OpenURL(...) end
function SetProfiling(...) end
function Restart() end
function Exit() end
function TakeScreenshot() end
function GetCloudProvider(fullPath) return nil, nil, nil end
function NewFileSearch(path, foldersOnly) return nil end

if not Deflate then function Deflate(data) return data end end
if not Inflate then function Inflate(data) return data end end

arg = arg or { }
dofile("Launch.lua")

launch.devMode = true
launch.noSSL = true
launch.CheckForUpdate = function() end
launch.ShowErrMsg = function(self, fmt, ...)
	self.lastErrMsg = string.format(tostring(fmt), ...)
end

runCallback("OnInit")
if not main then
	error("PoB2 OnInit failed: " .. tostring((launch and launch.lastErrMsg) or "main is nil"))
end
runCallback("OnFrame")

local dkjson = require("dkjson")
if main then main.slotOnlyTooltips = false end

local function safeNum(v)
	if type(v) ~= "number" or v ~= v or v == math.huge or v == -math.huge then
		return 0
	end
	return v
end

local function getBuild()
	if not main or not main.modes or not main.modes["BUILD"] then return nil end
	return main.modes["BUILD"]
end

local function rebuildCalcs(build)
	if build.itemsTab and build.itemsTab.UpdateSockets then
		pcall(function() build.itemsTab:UpdateSockets() end)
	end
	if build.configTab and build.configTab.BuildModList then
		pcall(function() build.configTab:BuildModList() end)
	end
	build.buildFlag = true
	pcall(function() build.calcsTab:BuildOutput() end)
	runCallback("OnFrame")
end

local function collectModLines(modList)
	local out = { }
	if type(modList) == "table" then
		for _, m in ipairs(modList) do
			if type(m) == "table" and m.line then
				table.insert(out, StripEscapes(tostring(m.line)))
			elseif type(m) == "string" then
				table.insert(out, StripEscapes(m))
			end
		end
	end
	return out
end

local function serializeItem(item)
	if not item then return nil end
	local name = StripEscapes(tostring(item.title or item.name or ""))
	local base = StripEscapes(tostring(item.baseName or ""))
	if name == "" then name = base end
	local raw = tostring(item.raw or "")
	local rarity = tostring(item.rarity or "RARE"):upper()
	local socketCount = 0
	if type(item.sockets) == "table" then
		socketCount = #item.sockets
	end
	local socketedRunes = { }
	if type(item.runes) == "table" then
		for _, r in ipairs(item.runes) do
			if type(r) == "string" and r ~= "" and r ~= "None" then
				table.insert(socketedRunes, StripEscapes(r))
			end
		end
	end
	if #socketedRunes == 0 and raw ~= "" then
		for rline in raw:gmatch("Rune:%s*([^\r\n]+)") do
			local cleanR = rline:gsub("^%s+", ""):gsub("%s+$", "")
			if cleanR ~= "" and cleanR ~= "None" then
				table.insert(socketedRunes, cleanR)
			end
		end
	end
	return {
		id = tonumber(item.id) or 0,
		name = name,
		base_name = base,
		rarity = rarity,
		ilvl = tonumber(item.itemLevel) or 0,
		quality = tonumber(item.quality) or 0,
		corrupted = (item.corrupted == true),
		sockets = socketCount > 0 and tostring(socketCount) or "",
		socket_count = socketCount,
		socketed_runes = socketedRunes,
		enchant_mods = collectModLines(item.enchantModLines),
		implicit_mods = collectModLines(item.implicitModLines),
		explicit_mods = collectModLines(item.explicitModLines),
		rune_mods = collectModLines(item.runeModLines),
		raw_text = raw,
	}
end

local CANONICAL_SLOTS = {
	{ slot = "Weapon 1", label = "Main Hand (Set I)", group = "set1" },
	{ slot = "Weapon 2", label = "Off Hand (Set I)", group = "set1" },
	{ slot = "Weapon 1 Swap", label = "Main Hand (Set II)", group = "set2" },
	{ slot = "Weapon 2 Swap", label = "Off Hand (Set II)", group = "set2" },
	{ slot = "Helmet", label = "Helmet", group = "armour" },
	{ slot = "Body Armour", label = "Body Armour", group = "armour" },
	{ slot = "Gloves", label = "Gloves", group = "armour" },
	{ slot = "Boots", label = "Boots", group = "armour" },
	{ slot = "Amulet", label = "Amulet", group = "jewellery" },
	{ slot = "Ring 1", label = "Ring 1", group = "jewellery" },
	{ slot = "Ring 2", label = "Ring 2", group = "jewellery" },
	{ slot = "Belt", label = "Belt", group = "jewellery" },
	{ slot = "Flask 1", label = "Life Flask", group = "flask" },
	{ slot = "Flask 2", label = "Mana Flask", group = "flask" },
	{ slot = "Charm 1", label = "Charm 1", group = "charm" },
	{ slot = "Charm 2", label = "Charm 2", group = "charm" },
	{ slot = "Charm 3", label = "Charm 3", group = "charm" },
}

local function extractSnapshot(build)
	local out = (build.calcsTab and build.calcsTab.mainOutput) or { }
	local spec = build.spec
	local className = (spec and spec.curClassName) or ""
	local ascName = (spec and spec.curAscendClassName) or ""
	local allocCount = 0
	if spec and spec.allocNodes then
		for _ in pairs(spec.allocNodes) do allocCount = allocCount + 1 end
	end

	local mainSkillName = ""
	if build.calcsTab and build.calcsTab.mainEnv and build.calcsTab.mainEnv.player and build.calcsTab.mainEnv.player.mainSkill then
		local sk = build.calcsTab.mainEnv.player.mainSkill
		if sk.activeEffect and sk.activeEffect.grantedEffect then
			mainSkillName = tostring(sk.activeEffect.grantedEffect.name or "")
		end
	end

	local stats = {
		full_dps = safeNum(out.FullDPS),
		combined_dps = safeNum(out.CombinedDPS),
		total_dps = safeNum(out.TotalDPS),
		hit_dps = safeNum(out.TotalDPS),
		ignite_dps = safeNum(out.IgniteDPS),
		bleed_dps = safeNum(out.BleedDPS),
		poison_dps = safeNum(out.TotalPoisonDPS),
		avg_damage = safeNum(out.AverageDamage),
		speed = safeNum(out.Speed),
		crit_chance = safeNum(out.CritChance),
		eff_crit_chance = safeNum(out.CritChance),
		crit_multi = safeNum(out.CritMultiplier) * 100,
		hit_chance = safeNum(out.HitChance),
		mana_cost = safeNum(out.ManaCost),
		life = safeNum(out.Life),
		energy_shield = safeNum(out.EnergyShield),
		ward = safeNum(out.Ward),
		mana = safeNum(out.Mana),
		spirit_total = safeNum(out.Spirit),
		spirit_unreserved = safeNum(out.SpiritUnreserved),
		total_ehp = safeNum(out.TotalEHP),
		armour = safeNum(out.Armour),
		evasion = safeNum(out.Evasion),
		block_chance = safeNum(out.EffectiveBlockChance or out.BlockChance),
		fire_res = safeNum(out.FireResist),
		cold_res = safeNum(out.ColdResist),
		lightning_res = safeNum(out.LightningResist),
		chaos_res = safeNum(out.ChaosResist),
		str = safeNum(out.Str),
		dex = safeNum(out.Dex),
		int = safeNum(out.Int),
		phys_max_hit = safeNum(out.PhysicalMaximumHitTaken),
		fire_max_hit = safeNum(out.FireMaximumHitTaken),
		cold_max_hit = safeNum(out.ColdMaximumHitTaken),
		lightning_max_hit = safeNum(out.LightningMaximumHitTaken),
		chaos_max_hit = safeNum(out.ChaosMaximumHitTaken),
	}

	local hasRing3 = false
	if build.calcsTab and build.calcsTab.mainEnv and build.calcsTab.mainEnv.modDB then
		local okR3, flR3 = pcall(function() return build.calcsTab.mainEnv.modDB:Flag(nil, "AdditionalRingSlot") end)
		if okR3 and flR3 == true then hasRing3 = true end
	end

	-- Equipped Gear (canonical slots + Ring 3 when enabled)
	local gear = { }
	local itemsTab = build.itemsTab
	if itemsTab and itemsTab.slots then
		for _, meta in ipairs(CANONICAL_SLOTS) do
			local sl = itemsTab.slots[meta.slot]
			local selItem = (sl and sl.selItemId and sl.selItemId ~= 0) and itemsTab.items[sl.selItemId] or nil
			table.insert(gear, {
				slot = meta.slot,
				label = meta.label,
				group = meta.group,
				empty = (selItem == nil),
				item = serializeItem(selItem),
			})
		end
		local r3Sl = itemsTab.slots["Ring 3"]
		local r3Item = (r3Sl and r3Sl.selItemId and r3Sl.selItemId ~= 0) and itemsTab.items[r3Sl.selItemId] or nil
		if hasRing3 or r3Item ~= nil then
			hasRing3 = true
			table.insert(gear, {
				slot = "Ring 3",
				label = "Ring 3",
				group = "jewellery",
				empty = (r3Item == nil),
				item = serializeItem(r3Item),
			})
		end
	end

	-- Allocated Jewel Sockets ONLY (verified against build.spec.allocNodes!)
	local jewels = { }
	if itemsTab and itemsTab.slots then
		local allocNodes = (spec and spec.allocNodes) or nil
		local rawSocks = { }
		for slotName, slot in pairs(itemsTab.slots) do
			if slot.nodeId and not slot.inactive then
				local nid = tonumber(slot.nodeId) or slot.nodeId
				local isAlloc = false
				if allocNodes ~= nil then
					isAlloc = (allocNodes[nid] ~= nil) or (allocNodes[slot.nodeId] ~= nil) or (allocNodes[tostring(nid)] ~= nil)
				else
					isAlloc = (not slot.shown or slot.shown())
				end
				if isAlloc then
					table.insert(rawSocks, { nodeId = tonumber(slot.nodeId) or 0, slotName = slotName, slot = slot })
				end
			end
		end
		table.sort(rawSocks, function(a, b) return a.nodeId < b.nodeId end)
		for idx, entry in ipairs(rawSocks) do
			local sl = entry.slot
			local selItem = (sl.selItemId and sl.selItemId ~= 0) and itemsTab.items[sl.selItemId] or nil
			table.insert(jewels, {
				index = idx,
				node_id = entry.nodeId,
				slot = entry.slotName,
				label = "Jewel #" .. tostring(idx),
				empty = (selItem == nil),
				item = serializeItem(selItem),
			})
		end
	end

	-- Skill Groups & Individual Skill DPS
	local skills = { }
	local fullDpsMap = { }
	if out.SkillDPS and type(out.SkillDPS) == "table" then
		for _, sd in ipairs(out.SkillDPS) do
			if sd.name then
				fullDpsMap[tostring(sd.name)] = safeNum(sd.dps)
			end
		end
	end
	local function gemColor(gem)
		local gd = gem.gemData
		if not gd then return "white" end
		local rs = tonumber(gd.reqStr) or 0
		local rd = tonumber(gd.reqDex) or 0
		local ri = tonumber(gd.reqInt) or 0
		if rs >= rd and rs >= ri and rs > 0 then return "str" end
		if rd >= rs and rd >= ri and rd > 0 then return "dex" end
		if ri >= rs and ri >= rd and ri > 0 then return "int" end
		local col = tostring(gd.color or ""):lower()
		if col == "1" or col == "r" or col == "str" then return "str" end
		if col == "2" or col == "g" or col == "dex" then return "dex" end
		if col == "3" or col == "b" or col == "int" then return "int" end
		return "white"
	end

	if build.skillsTab and build.skillsTab.socketGroupList then
		for idx, grp in ipairs(build.skillsTab.socketGroupList) do
			local gems = { }
			local primaryName = tostring(grp.label or "")
			local primaryColor = "white"
			if type(grp.gemList) == "table" then
				for gIdx, gem in ipairs(grp.gemList) do
					local gName = tostring(gem.nameSpec or (gem.gemData and gem.gemData.name) or "Gem")
					local isSup = (gem.gemData and gem.gemData.grantedEffect and gem.gemData.grantedEffect.support) == true
					local gCol = gemColor(gem)
					if primaryName == "" and not isSup then
						primaryName = gName
						primaryColor = gCol
					elseif primaryColor == "white" and not isSup then
						primaryColor = gCol
					end
					table.insert(gems, {
						index = gIdx,
						name = gName,
						level = tonumber(gem.level) or 1,
						quality = tonumber(gem.quality) or 0,
						enabled = (gem.enabled ~= false),
						is_support = isSup,
						color = gCol,
					})
				end
			end
			if primaryName == "" then primaryName = "Skill Group #" .. tostring(idx) end
			local grpDps = fullDpsMap[primaryName] or 0
			if idx == build.mainSocketGroup and grpDps == 0 then
				grpDps = safeNum(out.CombinedDPS or out.TotalDPS)
			end
			table.insert(skills, {
				index = idx,
				label = primaryName,
				color = primaryColor,
				slot = tostring(grp.slot or ""),
				enabled = (grp.enabled ~= false),
				include_full_dps = (grp.includeInFullDPS == true),
				is_main = (idx == build.mainSocketGroup),
				dps = grpDps,
				gems = gems,
			})
		end
	end

	-- Allocated Notables, Keystones & Full Allocated Node ID List from Passive Tree
	local notables = { }
	local allocNodeIds = { }
	local ascAllocCount = 0
	local mainAllocCount = 0
	if spec and spec.allocNodes then
		for nid, node in pairs(spec.allocNodes) do
			local numId = tonumber(nid)
			if numId then
				table.insert(allocNodeIds, numId)
			end
			if type(node) == "table" then
				local isAsc = (node.ascendancyName ~= nil and node.ascendancyName ~= "")
				if isAsc then
					if node.type ~= "ClassStart" and not node.isAscendancyStart then
						ascAllocCount = ascAllocCount + 1
					end
				else
					if node.type ~= "ClassStart" then
						mainAllocCount = mainAllocCount + 1
					end
				end
				if (node.type == "Notable" or node.type == "Keystone") and node.dn then
					local sdList = { }
					if type(node.sd) == "table" then
						for _, line in ipairs(node.sd) do
							table.insert(sdList, StripEscapes(tostring(line)))
						end
					end
					table.insert(notables, {
						id = numId or 0,
						name = StripEscapes(tostring(node.dn)),
						type = tostring(node.type),
						is_ascendancy = isAsc,
						stats = sdList,
					})
				end
			end
		end
		table.sort(allocNodeIds)
		table.sort(notables, function(a, b)
			if a.is_ascendancy ~= b.is_ascendancy then return a.is_ascendancy end
			if a.type ~= b.type then return a.type == "Keystone" end
			return a.name < b.name
		end)
	end

	-- Combat Configuration State
	local cfgInput = (build.configTab and build.configTab.input) or { }
	local config = {
		resistancePenalty = tonumber(cfgInput.resistancePenalty) or -60,
		enemyIsBoss = tostring(cfgInput.enemyIsBoss or "None"),
		conditionFullLife = (cfgInput.conditionFullLife == true),
		conditionLowLife = (cfgInput.conditionLowLife == true),
		usePowerCharges = (cfgInput.usePowerCharges == true),
		useFrenzyCharges = (cfgInput.useFrenzyCharges == true),
		useEnduranceCharges = (cfgInput.useEnduranceCharges == true),
		conditionEnemyShocked = (cfgInput.conditionEnemyShocked == true),
		conditionEnemyArmourBroken = (cfgInput.conditionEnemyArmourBroken == true),
		conditionEnemyIgnited = (cfgInput.conditionEnemyIgnited == true),
		conditionEnemyChilled = (cfgInput.conditionEnemyChilled == true),
		conditionEnemyFrozen = (cfgInput.conditionEnemyFrozen == true),
		customMods = tostring(cfgInput.customMods or ""),
	}

	return {
		ok = true,
		character = {
			name = tostring(build.buildName or "Character"),
			class_name = className,
			ascendancy_name = ascName,
			level = safeNum(build.characterLevel),
			allocated_passives = mainAllocCount,
			allocated_ascendancy = ascAllocCount,
			has_ring3 = hasRing3,
			main_skill_group = tonumber(build.mainSocketGroup) or 1,
			main_skill_name = mainSkillName,
		},
		stats = stats,
		gear = gear,
		jewels = jewels,
		skills = skills,
		notables = notables,
		allocated_node_ids = allocNodeIds,
		config = config,
	}
end

function wb_load_build_xml(xmlText, buildName)
	local name = (buildName and buildName ~= "") and buildName or "Build"
	local ok, err = pcall(function()
		main:SetMode("BUILD", false, name, xmlText)
		runCallback("OnFrame")
	end)
	if not ok then
		return dkjson.encode({ ok = false, error = "Erro ao carregar XML: " .. tostring(err) })
	end
	local build = getBuild()
	if not build then
		return dkjson.encode({ ok = false, error = "Build não inicializada no motor PoB2." })
	end
	rebuildCalcs(build)
	return dkjson.encode(extractSnapshot(build))
end

function wb_get_snapshot()
	local build = getBuild()
	if not build then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	return dkjson.encode(extractSnapshot(build))
end

function wb_set_level(levelStr)
	local build = getBuild()
	if not build then return dkjson.encode({ ok = false, error = "Nenhuma build carregada." }) end
	local lvl = tonumber(levelStr)
	if not lvl then return dkjson.encode({ ok = false, error = "Nível inválido." }) end
	lvl = math.max(1, math.min(100, math.floor(lvl)))
	build.characterLevel = lvl
	build.characterLevelAutoMode = false
	rebuildCalcs(build)
	return dkjson.encode(extractSnapshot(build))
end

function wb_set_main_skill(groupIdxStr)
	local build = getBuild()
	if not build then return dkjson.encode({ ok = false, error = "Nenhuma build carregada." }) end
	local idx = tonumber(groupIdxStr) or 1
	if build.skillsTab and build.skillsTab.socketGroupList and build.skillsTab.socketGroupList[idx] then
		build.mainSocketGroup = idx
		rebuildCalcs(build)
	end
	return dkjson.encode(extractSnapshot(build))
end

function wb_toggle_skill_group(groupIdxStr, enabledStr, fullDpsStr)
	local build = getBuild()
	if not build or not build.skillsTab then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	local idx = tonumber(groupIdxStr)
	local grp = idx and build.skillsTab.socketGroupList and build.skillsTab.socketGroupList[idx]
	if not grp then
		return dkjson.encode({ ok = false, error = "Skill group não encontrado." })
	end
	if enabledStr == "true" then grp.enabled = true
	elseif enabledStr == "false" then grp.enabled = false end
	if fullDpsStr == "true" then grp.includeInFullDPS = true
	elseif fullDpsStr == "false" then grp.includeInFullDPS = false end
	rebuildCalcs(build)
	return dkjson.encode(extractSnapshot(build))
end

function wb_list_gem_catalog()
	local build = getBuild()
	if not build or not build.data or not build.data.gems then
		return dkjson.encode({ ok = false, error = "Catálogo de gemas indisponível." })
	end
	local active = { }
	local support = { }
	local seenAct = { }
	local seenSup = { }
	for _, gd in pairs(build.data.gems) do
		if type(gd) == "table" and gd.name and gd.grantedEffect then
			if not gd.uniqueTriggered and not gd.grantedEffect.fromItem and not gd.grantedEffect.fromTree then
				local rs = tonumber(gd.reqStr) or 0
				local rd = tonumber(gd.reqDex) or 0
				local ri = tonumber(gd.reqInt) or 0
				local col = "white"
				if rs >= rd and rs >= ri and rs > 0 then col = "str"
				elseif rd >= rs and rd >= ri and rd > 0 then col = "dex"
				elseif ri >= rs and ri >= rd and ri > 0 then col = "int" end
				local nm = StripEscapes(tostring(gd.name))
				if gd.grantedEffect.support == true then
					if not seenSup[nm] then
						seenSup[nm] = true
						table.insert(support, { name = nm, color = col })
					end
				else
					if not seenAct[nm] then
						seenAct[nm] = true
						table.insert(active, { name = nm, color = col })
					end
				end
			end
		end
	end
	table.sort(active, function(a, b) return a.name < b.name end)
	table.sort(support, function(a, b) return a.name < b.name end)
	return dkjson.encode({ ok = true, active = active, support = support })
end

function wb_add_skill_group(labelStr)
	local build = getBuild()
	if not build or not build.skillsTab or not build.skillsTab.socketGroupList then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	local grp = {
		label = tostring(labelStr or ""),
		enabled = true,
		includeInFullDPS = false,
		gemList = { },
	}
	table.insert(build.skillsTab.socketGroupList, grp)
	pcall(function() build.skillsTab:ProcessSocketGroup(grp) end)
	rebuildCalcs(build)
	local snap = extractSnapshot(build)
	snap.added_group_index = #build.skillsTab.socketGroupList
	return dkjson.encode(snap)
end

function wb_remove_skill_group(groupIdxStr)
	local build = getBuild()
	if not build or not build.skillsTab or not build.skillsTab.socketGroupList then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	local idx = tonumber(groupIdxStr)
	if not idx or not build.skillsTab.socketGroupList[idx] then
		return dkjson.encode({ ok = false, error = "Skill group não encontrado." })
	end
	table.remove(build.skillsTab.socketGroupList, idx)
	local total = #build.skillsTab.socketGroupList
	if total == 0 then
		build.mainSocketGroup = 1
	elseif build.mainSocketGroup > total then
		build.mainSocketGroup = total
	elseif build.mainSocketGroup > idx then
		build.mainSocketGroup = build.mainSocketGroup - 1
	end
	rebuildCalcs(build)
	return dkjson.encode(extractSnapshot(build))
end

local function findGemSmart(skillsTab, gemName)
	local clean = tostring(gemName or ""):gsub("^%s+", ""):gsub("%s+$", "")
	if clean == "" then return "Nome da gema vazio.", nil end
	local err, gd = skillsTab:FindSkillGem(clean)
	if not err and gd then return nil, gd end
	-- Auto-resolve ambiguous base names (e.g. "Brutality" -> "Brutality I" / "Brutality II")
	for _, suffix in ipairs({ " I", " II", " III" }) do
		local e2, gd2 = skillsTab:FindSkillGem(clean .. suffix)
		if not e2 and gd2 then return nil, gd2 end
	end
	return err or ("Gema não encontrada: " .. clean), nil
end

function wb_add_gem(groupIdxStr, gemName, levelStr, qualityStr)
	local build = getBuild()
	if not build or not build.skillsTab then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	local gIdx = tonumber(groupIdxStr)
	local grp = gIdx and build.skillsTab.socketGroupList and build.skillsTab.socketGroupList[gIdx]
	if not grp then
		return dkjson.encode({ ok = false, error = "Skill group não encontrado." })
	end
	local err, gd = findGemSmart(build.skillsTab, gemName)
	if err or not gd then
		return dkjson.encode({ ok = false, error = tostring(err or ("Gema não encontrada: " .. tostring(gemName))) })
	end
	local lvl = tonumber(levelStr)
	if not lvl or lvl <= 0 then
		local okL, autoL = pcall(function() return build.skillsTab:ProcessGemLevel(gd) end)
		lvl = (okL and tonumber(autoL)) or math.min(20, math.max(1, math.floor((build.characterLevel or 20) / 4)))
	end
	lvl = math.max(1, math.min(40, math.floor(lvl)))
	local qual = math.max(0, math.min(30, math.floor(tonumber(qualityStr) or 0)))
	local gemInst = {
		gemId = gd.id,
		skillId = gd.grantedEffectId,
		nameSpec = gd.name,
		level = lvl,
		quality = qual,
		enabled = true,
		count = 1,
	}
	grp.gemList = grp.gemList or { }
	table.insert(grp.gemList, gemInst)
	pcall(function() build.skillsTab:ProcessSocketGroup(grp) end)
	rebuildCalcs(build)
	return dkjson.encode(extractSnapshot(build))
end

function wb_replace_gem(groupIdxStr, gemIdxStr, newGemName)
	local build = getBuild()
	if not build or not build.skillsTab then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	local gIdx = tonumber(groupIdxStr)
	local mIdx = tonumber(gemIdxStr)
	local grp = gIdx and build.skillsTab.socketGroupList and build.skillsTab.socketGroupList[gIdx]
	local gem = grp and mIdx and grp.gemList and grp.gemList[mIdx]
	if not gem then
		return dkjson.encode({ ok = false, error = "Gema não encontrada." })
	end
	local err, gd = findGemSmart(build.skillsTab, newGemName)
	if err or not gd then
		return dkjson.encode({ ok = false, error = tostring(err or ("Gema não encontrada: " .. tostring(newGemName))) })
	end
	gem.gemId = gd.id
	gem.skillId = gd.grantedEffectId
	gem.nameSpec = gd.name
	gem.gemData = gd
	pcall(function() build.skillsTab:ProcessSocketGroup(grp) end)
	rebuildCalcs(build)
	return dkjson.encode(extractSnapshot(build))
end

function wb_remove_gem(groupIdxStr, gemIdxStr)
	local build = getBuild()
	if not build or not build.skillsTab then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	local gIdx = tonumber(groupIdxStr)
	local mIdx = tonumber(gemIdxStr)
	local grp = gIdx and build.skillsTab.socketGroupList and build.skillsTab.socketGroupList[gIdx]
	if not grp or not mIdx or not grp.gemList or not grp.gemList[mIdx] then
		return dkjson.encode({ ok = false, error = "Gema não encontrada." })
	end
	table.remove(grp.gemList, mIdx)
	pcall(function() build.skillsTab:ProcessSocketGroup(grp) end)
	rebuildCalcs(build)
	return dkjson.encode(extractSnapshot(build))
end

function wb_update_gem(groupIdxStr, gemIdxStr, levelStr, qualityStr, enabledStr)
	local build = getBuild()
	if not build or not build.skillsTab then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	local gIdx = tonumber(groupIdxStr)
	local mIdx = tonumber(gemIdxStr)
	local grp = gIdx and build.skillsTab.socketGroupList and build.skillsTab.socketGroupList[gIdx]
	local gem = grp and mIdx and grp.gemList and grp.gemList[mIdx]
	if not gem then
		return dkjson.encode({ ok = false, error = "Gema não encontrada." })
	end
	if levelStr and levelStr ~= "" then
		local lv = tonumber(levelStr)
		if lv then gem.level = math.max(1, math.min(40, math.floor(lv))) end
	end
	if qualityStr and qualityStr ~= "" then
		local q = tonumber(qualityStr)
		if q then gem.quality = math.max(0, math.min(30, math.floor(q))) end
	end
	if enabledStr == "true" then gem.enabled = true
	elseif enabledStr == "false" then gem.enabled = false end
	rebuildCalcs(build)
	return dkjson.encode(extractSnapshot(build))
end

function wb_set_config(key, valType, valStr)
	local build = getBuild()
	if not build or not build.configTab or not build.configTab.input then
		return dkjson.encode({ ok = false, error = "ConfigTab indisponível." })
	end
	local inp = build.configTab.input
	if valType == "bool" then
		inp[key] = (valStr == "true")
	elseif valType == "number" then
		inp[key] = tonumber(valStr) or 0
	else
		inp[key] = tostring(valStr or "")
	end
	rebuildCalcs(build)
	return dkjson.encode(extractSnapshot(build))
end

function wb_preview_item(slotName, rawItemText)
	local build = getBuild()
	if not build or not build.itemsTab or not build.calcsTab then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	local okNew, newItem = pcall(function()
		local it = new("Item"):Item(rawItemText)
		if it and it.base then
			it:NormaliseQuality()
			it:BuildModList()
		end
		return it
	end)
	if not okNew or not newItem or not newItem.base then
		return dkjson.encode({ ok = false, error = "Texto não reconhecido como item válido de Path of Exile 2." })
	end
	local slot = build.itemsTab.slots[slotName]
	if not slot then
		local altSlot = newItem:GetPrimarySlot()
		if altSlot and build.itemsTab.slots[altSlot] then
			slotName = altSlot
			slot = build.itemsTab.slots[altSlot]
		end
	end
	if not slot then
		return dkjson.encode({ ok = false, error = "Slot inválido: " .. tostring(slotName) })
	end

	local calcFunc, calcBase = build.calcsTab:GetMiscCalculator()
	local baseOut = calcBase or build.calcsTab.mainOutput or { }
	local baseDps = safeNum(baseOut.FullDPS)
	if baseDps <= 0 then baseDps = safeNum(baseOut.CombinedDPS or baseOut.TotalDPS) end
	local baseEhp = safeNum(baseOut.TotalEHP)
	local baseLife = safeNum(baseOut.Life)
	local baseEs = safeNum(baseOut.EnergyShield)

	local okCalc, newOut = pcall(function()
		return calcFunc({ repSlotName = slotName, repItem = newItem })
	end)
	if not okCalc or not newOut then
		return dkjson.encode({ ok = false, error = "Falha ao simular item: " .. tostring(newOut) })
	end

	local newDps = safeNum(newOut.FullDPS)
	if newDps <= 0 then newDps = safeNum(newOut.CombinedDPS or newOut.TotalDPS) end
	local newEhp = safeNum(newOut.TotalEHP)
	local dpsPct = baseDps > 0 and ((newDps - baseDps) / baseDps * 100) or 0
	local ehpPct = baseEhp > 0 and ((newEhp - baseEhp) / baseEhp * 100) or 0

	return dkjson.encode({
		ok = true,
		slot = slotName,
		item = serializeItem(newItem),
		dps_base = baseDps,
		dps_new = newDps,
		dps_diff = newDps - baseDps,
		dps_pct = dpsPct,
		ehp_base = baseEhp,
		ehp_new = newEhp,
		ehp_diff = newEhp - baseEhp,
		ehp_pct = ehpPct,
		life_diff = safeNum(newOut.Life) - baseLife,
		es_diff = safeNum(newOut.EnergyShield) - baseEs,
		fire_res_diff = safeNum(newOut.FireResist) - safeNum(baseOut.FireResist),
		cold_res_diff = safeNum(newOut.ColdResist) - safeNum(baseOut.ColdResist),
		light_res_diff = safeNum(newOut.LightningResist) - safeNum(baseOut.LightningResist),
		chaos_res_diff = safeNum(newOut.ChaosResist) - safeNum(baseOut.ChaosResist),
	})
end

function wb_equip_item(slotName, rawItemText)
	local build = getBuild()
	if not build or not build.itemsTab then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	local okNew, newItem = pcall(function()
		local it = new("Item"):Item(rawItemText)
		if it and it.base then
			it:NormaliseQuality()
			it:BuildModList()
		end
		return it
	end)
	if not okNew or not newItem or not newItem.base then
		return dkjson.encode({ ok = false, error = "Texto não reconhecido como item válido de Path of Exile 2." })
	end
	local slot = build.itemsTab.slots[slotName]
	if not slot then
		local altSlot = newItem:GetPrimarySlot()
		if altSlot and build.itemsTab.slots[altSlot] then
			slotName = altSlot
			slot = build.itemsTab.slots[altSlot]
		end
	end
	if not slot then
		return dkjson.encode({ ok = false, error = "Slot inválido: " .. tostring(slotName) })
	end

	build.itemsTab:AddItem(newItem, true)
	slot:SetSelItemId(newItem.id)
	build.itemsTab:PopulateSlots()
	rebuildCalcs(build)
	local snap = extractSnapshot(build)
	snap.equipped_slot = slotName
	return dkjson.encode(snap)
end

function wb_unequip_slot(slotName)
	local build = getBuild()
	if not build or not build.itemsTab then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	local slot = build.itemsTab.slots[slotName]
	if not slot then
		return dkjson.encode({ ok = false, error = "Slot inválido: " .. tostring(slotName) })
	end
	slot:SetSelItemId(0)
	build.itemsTab:PopulateSlots()
	rebuildCalcs(build)
	return dkjson.encode(extractSnapshot(build))
end

function wb_compute_trade_impact()
	local build = getBuild()
	if not build or not build.itemsTab or not build.calcsTab then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	local calcFunc, calcBase = build.calcsTab:GetMiscCalculator()
	local baseOut = calcBase or build.calcsTab.mainOutput or { }
	local baseDps = safeNum(baseOut.FullDPS)
	if baseDps <= 0 then baseDps = safeNum(baseOut.CombinedDPS or baseOut.TotalDPS) end
	local baseEhp = safeNum(baseOut.TotalEHP)

	local rows = { }

	local function evalSlot(slotName, label, itemObj)
		if not itemObj then return end
		local sl = build.itemsTab.slots[slotName]
		if not sl then return end
		local savedId = sl.selItemId
		local okC, outWithout = pcall(function()
			sl.selItemId = 0
			local cFn = build.calcsTab:GetMiscCalculator()
			return cFn({})
		end)
		sl.selItemId = savedId
		local dpsShare = 0
		local ehpShare = 0
		if okC and outWithout then
			local wDps = safeNum(outWithout.FullDPS)
			if wDps <= 0 then wDps = safeNum(outWithout.CombinedDPS or outWithout.TotalDPS) end
			local wEhp = safeNum(outWithout.TotalEHP)
			if baseDps > 0 then dpsShare = ((baseDps - wDps) / baseDps) * 100 end
			if baseEhp > 0 then ehpShare = ((baseEhp - wEhp) / baseEhp) * 100 end
		end
		table.insert(rows, {
			slot = slotName,
			label = label,
			item_name = StripEscapes(tostring(itemObj.title or itemObj.name or itemObj.baseName or "")),
			base_name = StripEscapes(tostring(itemObj.baseName or "")),
			rarity = tostring(itemObj.rarity or "RARE"):upper(),
			dps_pct = math.floor(dpsShare * 10 + 0.5) / 10,
			ehp_pct = math.floor(ehpShare * 10 + 0.5) / 10,
		})
	end

	for _, meta in ipairs(CANONICAL_SLOTS) do
		if meta.group ~= "flask" and meta.group ~= "charm" then
			local sl = build.itemsTab.slots[meta.slot]
			local it = (sl and sl.selItemId and sl.selItemId ~= 0) and build.itemsTab.items[sl.selItemId] or nil
			evalSlot(meta.slot, meta.label, it)
		end
	end

	-- Include allocated filled jewels
	local allocNodes = (build.spec and build.spec.allocNodes) or nil
	local rawSocks = { }
	for slotName, slot in pairs(build.itemsTab.slots) do
		if slot.nodeId and not slot.inactive then
			local nid = tonumber(slot.nodeId) or slot.nodeId
			local isAlloc = (allocNodes == nil) or (allocNodes[nid] ~= nil) or (allocNodes[slot.nodeId] ~= nil)
			if isAlloc and slot.selItemId and slot.selItemId ~= 0 then
				table.insert(rawSocks, { nodeId = tonumber(slot.nodeId) or 0, slotName = slotName, slot = slot })
			end
		end
	end
	table.sort(rawSocks, function(a, b) return a.nodeId < b.nodeId end)
	for idx, entry in ipairs(rawSocks) do
		local it = build.itemsTab.items[entry.slot.selItemId]
		evalSlot(entry.slotName, "Jewel #" .. tostring(idx), it)
	end

	return dkjson.encode({
		ok = true,
		base_dps = baseDps,
		base_ehp = baseEhp,
		rows = rows,
	})
end

function wb_toggle_node(nodeIdStr)
	local build = getBuild()
	if not build or not build.spec then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	local spec = build.spec
	local nid = tonumber(nodeIdStr)
	if not nid then
		return dkjson.encode({ ok = false, error = "ID de nó inválido." })
	end
	local node = spec.nodes and spec.nodes[nid]
	if not node then
		return dkjson.encode({ ok = false, error = "Nó não encontrado nesta árvore: " .. tostring(nid) })
	end
	if node.type == "ClassStart" or node.isAscendancyStart then
		return dkjson.encode({ ok = false, error = "Nó inicial da classe não pode ser removido." })
	end
	local action = "allocated"
	if spec.allocNodes and spec.allocNodes[nid] then
		local okD, errD = pcall(function() spec:DeallocNode(node) end)
		if not okD then
			return dkjson.encode({ ok = false, error = "Erro ao desalocar nó: " .. tostring(errD) })
		end
		action = "deallocated"
	else
		local okA, errA = pcall(function() spec:AllocNode(node) end)
		if not okA then
			return dkjson.encode({ ok = false, error = "Erro ao alocar nó: " .. tostring(errA) })
		end
		action = "allocated"
	end
	if spec.BuildAllDependsAndPaths then
		pcall(function() spec:BuildAllDependsAndPaths() end)
	end
	rebuildCalcs(build)
	local snap = extractSnapshot(build)
	snap.tree_action = action
	snap.toggled_node_id = nid
	return dkjson.encode(snap)
end

function wb_compute_node_power(maxNodesStr)
	local build = getBuild()
	if not build or not build.spec or not build.calcsTab then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada." })
	end
	local spec = build.spec
	local maxN = tonumber(maxNodesStr) or 55
	if maxN < 10 then maxN = 10 end
	if maxN > 120 then maxN = 120 end

	local calcFunc, calcBase = build.calcsTab:GetMiscCalculator()
	local baseOut = calcBase or build.calcsTab.mainOutput or { }
	local baseDps = safeNum(baseOut.FullDPS)
	if baseDps <= 0 then baseDps = safeNum(baseOut.CombinedDPS or baseOut.TotalDPS) end
	local baseEhp = safeNum(baseOut.TotalEHP)
	local baseLife = safeNum(baseOut.Life)
	local baseEs = safeNum(baseOut.EnergyShield)

	local curAsc = tostring(spec.curAscendClassName or "")
	local candidates = { }
	if spec.nodes then
		for nid, node in pairs(spec.nodes) do
			if type(node) == "table" and not (spec.allocNodes and spec.allocNodes[nid]) then
				if (node.type == "Notable" or node.type == "Keystone") and node.dn then
					local isAsc = (node.ascendancyName ~= nil and node.ascendancyName ~= "")
					if (not isAsc) or (node.ascendancyName == curAsc) then
						local pLen = (type(node.path) == "table" and #node.path > 0) and #node.path or 99
						if pLen <= 12 then
							table.insert(candidates, { id = tonumber(nid) or 0, node = node, dist = pLen })
						end
					end
				end
			end
		end
	end
	table.sort(candidates, function(a, b) return a.dist < b.dist end)

	local powers = { }
	local tested = 0
	for _, cand in ipairs(candidates) do
		if tested >= maxN then break end
		local okC, out = pcall(function()
			return calcFunc({ addNodes = { [cand.node] = true } })
		end)
		if okC and out then
			tested = tested + 1
			local nDps = safeNum(out.FullDPS)
			if nDps <= 0 then nDps = safeNum(out.CombinedDPS or out.TotalDPS) end
			local nEhp = safeNum(out.TotalEHP)
			local dpsPct = baseDps > 0 and ((nDps - baseDps) / baseDps * 100) or 0
			local ehpPct = baseEhp > 0 and ((nEhp - baseEhp) / baseEhp * 100) or 0
			powers[tostring(cand.id)] = {
				id = cand.id,
				name = StripEscapes(tostring(cand.node.dn or "")),
				dps_pct = math.floor(dpsPct * 10 + 0.5) / 10,
				ehp_pct = math.floor(ehpPct * 10 + 0.5) / 10,
				life_diff = math.floor(safeNum(out.Life) - baseLife + 0.5),
				es_diff = math.floor(safeNum(out.EnergyShield) - baseEs + 0.5),
				path_len = cand.dist,
			}
		end
	end

	return dkjson.encode({
		ok = true,
		evaluated = tested,
		powers = powers,
	})
end

function wb_export_xml()
	local build = getBuild()
	if not build or not build.SaveDB then
		return dkjson.encode({ ok = false, error = "Build não carregada ou SaveDB indisponível." })
	end
	local okS, xmlStr = pcall(function() return build:SaveDB("xml") end)
	if not okS or type(xmlStr) ~= "string" or xmlStr == "" then
		return dkjson.encode({ ok = false, error = "Falha ao serializar XML: " .. tostring(xmlStr) })
	end
	return dkjson.encode({ ok = true, xml = xmlStr })
end

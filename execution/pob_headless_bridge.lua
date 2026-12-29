-- PoE2-Nexus Headless Bridge for Path of Building Community (PoE2)
-- Runs strictly against the user's local Path of Building (PoE2) Lua engine (zero game memory access).

local pobDir = _POB_DIR or "."
local userDir = _POB_USER_DIR or pobDir

-- Callback table & stubs expected by Path of Building (SimpleGraphic host API)
local callbackTable = { }
local mainObject

local function runCallback(name, ...)
	if callbackTable[name] then
		return callbackTable[name](...)
	elseif mainObject and mainObject[name] then
		return mainObject[name](mainObject, ...)
	end
end

function SetCallback(name, func)
	callbackTable[name] = func
end

function GetCallback(name)
	return callbackTable[name]
end

function SetMainObject(obj)
	mainObject = obj
end

-- Image handle stub
local imageHandleClass = { }
imageHandleClass.__index = imageHandleClass
function NewImageHandle()
	return setmetatable({ }, imageHandleClass)
end
function imageHandleClass:Load(fileName, ...)
	self.valid = true
end
function imageHandleClass:Unload()
	self.valid = false
end
function imageHandleClass:IsValid()
	return self.valid
end
function imageHandleClass:SetLoadingPriority(pri) end
function imageHandleClass:ImageSize()
	return 1, 1
end

-- Rendering & Input stubs (headless)
function RenderInit(...) end
function GetScreenSize()
	return 1920, 1080
end
function GetScreenScale()
	return 1.0
end
function GetDPIScaleOverridePercent()
	return 0
end
function SetDPIScaleOverridePercent(scale) end
function SetClearColor(r, g, b, a) end
function SetDrawLayer(layer, subLayer) end
function SetViewport(x, y, width, height) end
function SetDrawColor(r, g, b, a) end
function DrawImage(imgHandle, left, top, width, height, tcLeft, tcTop, tcRight, tcBottom) end
function DrawImageQuad(imageHandle, x1, y1, x2, y2, x3, y3, x4, y4, s1, t1, s2, t2, s3, t3, s4, t4) end
function DrawString(left, top, align, height, font, text) end
function DrawStringWidth(height, font, text)
	return #(text or "") * 7
end
function DrawStringCursorIndex(height, font, text, cursorX, cursorY)
	return 0
end
function StripEscapes(text)
	if not text then return "" end
	local clean = text:gsub("%^%d", ""):gsub("%^x%x%x%x%x%x%x", "")
	return clean
end
function GetAsyncCount()
	return 0
end
function SetWindowTitle(title) end
function GetCursorPos()
	return 0, 0
end
function SetCursorPos(x, y) end
function ShowCursor(doShow) end
function IsKeyDown(keyName)
	return false
end
function Copy(text) end
function Paste()
	return ""
end
function GetTime()
	return math.floor(os.clock() * 1000)
end
function GetScriptPath()
	return pobDir
end
function GetRuntimePath()
	return pobDir
end
function GetUserPath()
	return userDir
end
function MakeDir(path) end
function RemoveDir(path) end
function SetWorkDir(path) end
function GetWorkDir()
	return pobDir
end
function LaunchSubScript(scriptText, funcList, subList, ...) end
function AbortSubScript(ssID) end
function IsSubScriptRunning(ssID)
	return false
end
function LoadModule(fileName, ...)
	if not fileName:match("%.lua$") then
		fileName = fileName .. ".lua"
	end
	local func, err = loadfile(fileName)
	if not func then
		func, err = loadfile(pobDir .. "/" .. fileName)
	end
	if func then
		return func(...)
	else
		error("LoadModule() error loading '" .. fileName .. "': " .. tostring(err))
	end
end
function PLoadModule(fileName, ...)
	if not fileName:match("%.lua$") then
		fileName = fileName .. ".lua"
	end
	local func, err = loadfile(fileName)
	if not func then
		func, err = loadfile(pobDir .. "/" .. fileName)
	end
	if func then
		return PCall(func, ...)
	else
		return "PLoadModule() error loading '" .. fileName .. "': " .. tostring(err)
	end
end
function PCall(func, ...)
	local ret = { pcall(func, ...) }
	if ret[1] then
		table.remove(ret, 1)
		return nil, unpack(ret)
	else
		return ret[2]
	end
end
function ConPrintf(fmt, ...) end
function ConPrintTable(tbl, noRecurse) end
function ConExecute(cmd) end
function ConClear() end
function SpawnProcess(cmdName, args) end
function OpenURL(url) end
function SetProfiling(isEnabled) end
function Restart() end
function Exit() end
function TakeScreenshot() end
function GetCloudProvider(fullPath)
	return nil, nil, nil
end
function NewFileSearch(path, foldersOnly)
	return nil
end

-- Deflate / Inflate are provided by Python host via _PY_DEFLATE / _PY_INFLATE when available
if not Deflate then
	function Deflate(data)
		return data
	end
end
if not Inflate then
	function Inflate(data)
		return data
	end
end

-- Silence noisy prints from PoB internals; keep errors capturable
arg = arg or { }

-- Bootstrap PoB2 Launch.lua
dofile("Launch.lua")

-- Prevent auto-update checks or network calls in headless mode
launch.devMode = true
launch.noSSL = true
launch.CheckForUpdate = function() end
launch.ShowErrMsg = function(self, fmt, ...)
	self.lastErrMsg = string.format(tostring(fmt), ...)
end

runCallback("OnInit")
if not main then
	error("Falha no OnInit do PoB2: " .. tostring((launch and launch.lastErrMsg) or "main object is nil"))
end
runCallback("OnFrame")

local dkjson = require("dkjson")

-- Ensure we don't restrict comparisons to a single slot (show Ring 1 & Ring 2, Weapon 1 & 2, etc.)
if main then
	main.slotOnlyTooltips = false
end

local function makeCaptureTooltip()
	local tt = { lines = { } }
	function tt:AddLine(size, text, font)
		table.insert(self.lines, {
			size = size or 14,
			text = tostring(text or ""),
		})
	end
	function tt:AddSeparator(size)
		table.insert(self.lines, {
			separator = true,
			size = size or 10,
		})
	end
	return tt
end

local function safeNumber(val)
	if type(val) ~= "number" or val ~= val or val == math.huge or val == -math.huge then
		return 0
	end
	return val
end

local function calcDelta(baseVal, newVal)
	local b = safeNumber(baseVal)
	local n = safeNumber(newVal)
	local diff = n - b
	local pct = 0
	if b ~= 0 then
		pct = (diff / math.abs(b)) * 100
	elseif n ~= 0 then
		pct = 100
	end
	return {
		base = b,
		new = n,
		diff = diff,
		pct = pct,
	}
end

local function getBuildObject()
	if not main or not main.modes or not main.modes["BUILD"] then
		return nil
	end
	return main.modes["BUILD"]
end

local _SAVED_WEAPON_SET_STATE = nil

function pob_set_weapon_set(targetSetStr)
	local build = getBuildObject()
	if not build or not build.itemsTab or not build.itemsTab.activeItemSet then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada no PoB2." })
	end
	local itemsTab = build.itemsTab
	local mode = tostring(targetSetStr or "restore")

	if mode == "restore" then
		if _SAVED_WEAPON_SET_STATE then
			local st = _SAVED_WEAPON_SET_STATE
			if build.skillsTab and build.skillsTab.socketGroupList and st.saved_skills then
				for idx, sv in pairs(st.saved_skills) do
					local g = build.skillsTab.socketGroupList[idx]
					if g then
						g.set1 = sv.set1
						g.set2 = sv.set2
						g.usingSkillSet = sv.usingSkillSet
					end
				end
			end
			itemsTab.activeItemSet.weaponSet = st.prev_ws or 1
			_SAVED_WEAPON_SET_STATE = nil
			build.buildFlag = true
			runCallback("OnFrame")
		end
		return dkjson.encode({ ok = true, weapon_set = itemsTab.activeItemSet.weaponSet or 1 })
	end

	local targetNum = tonumber(mode) or 1
	if not _SAVED_WEAPON_SET_STATE then
		_SAVED_WEAPON_SET_STATE = {
			prev_ws = itemsTab.activeItemSet.weaponSet or 1,
			saved_skills = {},
		}
	end

	if targetNum == 2 and build.skillsTab and build.skillsTab.socketGroupList then
		-- Verifica se alguma skill principal/FullDPS já está habilitada no Set 2
		local hasSet2Main = false
		for i, g in ipairs(build.skillsTab.socketGroupList) do
			if (i == build.mainSocketGroup or g.includeInFullDPS) and g.enabled and g.set2 then
				hasSet2Main = true
				break
			end
		end
		if not hasSet2Main then
			for i, g in ipairs(build.skillsTab.socketGroupList) do
				if i == build.mainSocketGroup or g.includeInFullDPS then
					if not _SAVED_WEAPON_SET_STATE.saved_skills[i] then
						_SAVED_WEAPON_SET_STATE.saved_skills[i] = {
							set1 = g.set1,
							set2 = g.set2,
							usingSkillSet = g.usingSkillSet,
						}
					end
					if g.set2 ~= nil then g.set2 = true end
					g.usingSkillSet = 2
				end
			end
		end
	end

	itemsTab.activeItemSet.weaponSet = targetNum
	build.buildFlag = true
	runCallback("OnFrame")
	local envWs = (build.calcsTab and build.calcsTab.mainEnv and build.calcsTab.mainEnv.weaponSet) or targetNum
	return dkjson.encode({ ok = true, weapon_set = envWs })
end

function pob_load_build_xml(xmlText, buildName)
	if not main then
		return dkjson.encode({ ok = false, error = "PoB2 main object not initialized." })
	end
	_SAVED_WEAPON_SET_STATE = nil
	launch.lastErrMsg = nil
	local name = buildName or "Build"
	local ok, err = pcall(function()
		main:SetMode("BUILD", false, name, xmlText)
		runCallback("OnFrame")
		runCallback("OnFrame")
	end)
	if not ok then
		return dkjson.encode({ ok = false, error = tostring(err) })
	end
	if launch.lastErrMsg then
		return dkjson.encode({ ok = false, error = tostring(launch.lastErrMsg) })
	end

	local build = getBuildObject()
	if not build or not build.calcsTab then
		return dkjson.encode({ ok = false, error = "Build failed to load into PoB2." })
	end

	-- Ensure stat differences are enabled and outputs are freshly computed
	if build.itemsTab then
		build.itemsTab.showStatDifferences = true
	end
	build.buildFlag = true
	runCallback("OnFrame")

	local out = (build.calcsTab and build.calcsTab.mainOutput) or { }
	local className = ""
	if build.spec and build.spec.curClassName then
		className = build.spec.curClassName
	end
	if build.spec and build.spec.curAscendClassName and build.spec.curAscendClassName ~= "None" and build.spec.curAscendClassName ~= "" then
		className = build.spec.curAscendClassName
	end

	local mainSkillName = ""
	if build.calcsTab and build.calcsTab.mainEnv and build.calcsTab.mainEnv.player and build.calcsTab.mainEnv.player.mainSkill then
		local sk = build.calcsTab.mainEnv.player.mainSkill
		if sk.activeEffect and sk.activeEffect.grantedEffect then
			mainSkillName = sk.activeEffect.grantedEffect.name or ""
		end
	end

	-- Coleta apenas os Jewel Sockets REALMENTE ALOCADOS na árvore ativa do personagem (preenchidos E vazios!)
	local jewelSockets = { }
	if build.itemsTab and build.itemsTab.slots then
		local allocNodes = (build.spec and build.spec.allocNodes) or nil
		local rawSocks = { }
		for slotName, slot in pairs(build.itemsTab.slots) do
			if slot.nodeId and not slot.inactive then
				local nid = tonumber(slot.nodeId) or slot.nodeId
				local isAllocated = false
				if allocNodes ~= nil then
					isAllocated = (allocNodes[nid] ~= nil) or (allocNodes[slot.nodeId] ~= nil) or (allocNodes[tostring(nid)] ~= nil)
				else
					isAllocated = (not slot.shown or slot.shown())
				end
				if isAllocated then
					table.insert(rawSocks, { nodeId = tonumber(slot.nodeId) or 0, slotName = slotName, slot = slot })
				end
			end
		end
		table.sort(rawSocks, function(a, b) return a.nodeId < b.nodeId end)
		for idx, entry in ipairs(rawSocks) do
			local sl = entry.slot
			local selItem = (sl.selItemId and sl.selItemId ~= 0) and build.itemsTab.items[sl.selItemId] or nil
			table.insert(jewelSockets, {
				index = idx,
				node_id = entry.nodeId,
				slot_name = entry.slotName,
				slot_label = sl.label or ("Socket #" .. tostring(idx)),
				item_name = selItem and (selItem.title or selItem.name or "") or "",
				base_name = selItem and (selItem.baseName or "") or "",
				empty = (selItem == nil),
			})
		end
	end

	return dkjson.encode({
		ok = true,
		build_name = name,
		class_name = className,
		character_level = safeNumber(build.characterLevel),
		main_skill = mainSkillName,
		full_dps = safeNumber(out.FullDPS),
		combined_dps = safeNumber(out.CombinedDPS),
		total_dps = safeNumber(out.TotalDPS),
		total_ehp = safeNumber(out.TotalEHP),
		life = safeNumber(out.Life),
		energy_shield = safeNumber(out.EnergyShield),
		jewel_sockets = jewelSockets,
	})
end

function pob_compare_item(rawItemText)
	local build = getBuildObject()
	if not build or not build.itemsTab or not build.calcsTab then
		return dkjson.encode({ ok = false, error = "Nenhuma build carregada no PoB2." })
	end

	local ok, resultOrErr = pcall(function()
		local itemsTab = build.itemsTab
		itemsTab.showStatDifferences = true
		main.slotOnlyTooltips = false

		-- Parse item exactly like PoB2 does on Ctrl+V
		local item = new("Item"):Item(rawItemText)
		if not item or not item.base then
			return { ok = false, error = "Texto da área de transferência não é um item equipável reconhecido pelo PoB2." }
		end

		item:NormaliseQuality()
		item:BuildModList()

		local calcFunc, calcBase = build.calcsTab:GetMiscCalculator()
		local base = item.base

		-- Collect unsupported mod warnings (like "Decimating Strike (Not supported in PoB yet)")
		local unsupportedMods = { }
		for _, listName in ipairs({ "enchantModLines", "runeModLines", "implicitModLines", "explicitModLines", "buffModLines" }) do
			local modList = item[listName]
			if type(modList) == "table" then
				for _, ml in ipairs(modList) do
					if (ml.extra or ml.unsupported) and ml.line then
						table.insert(unsupportedMods, StripEscapes(ml.line))
					end
				end
			end
		end

		local slotComparisons = { }

		local function buildSlotEntry(slotLabel, slotName, replacedItem, output, headerText)
			local tt = makeCaptureTooltip()
			build:AddStatComparesToTooltip(tt, calcBase, output, headerText)

			-- Choose best DPS metric: FullDPS if configured (>0), else CombinedDPS, else TotalDPS
			local baseFull = safeNumber(calcBase.FullDPS)
			local newFull = safeNumber(output.FullDPS)
			local baseComb = safeNumber(calcBase.CombinedDPS)
			local newComb = safeNumber(output.CombinedDPS)
			local baseTot = safeNumber(calcBase.TotalDPS)
			local newTot = safeNumber(output.TotalDPS)

			local primaryDpsLabel = "Full DPS"
			local primaryDps = calcDelta(baseFull, newFull)
			if baseFull == 0 and newFull == 0 then
				if baseComb ~= 0 or newComb ~= 0 then
					primaryDpsLabel = "Combined DPS"
					primaryDps = calcDelta(baseComb, newComb)
				else
					primaryDpsLabel = "Total DPS"
					primaryDps = calcDelta(baseTot, newTot)
				end
			end

			local ehpDelta = calcDelta(calcBase.TotalEHP, output.TotalEHP)
			local lifeDelta = calcDelta(calcBase.Life, output.Life)
			local esDelta = calcDelta(calcBase.EnergyShield, output.EnergyShield)

			table.insert(slotComparisons, {
				slot_name = slotName or slotLabel,
				slot_label = slotLabel or slotName,
				replaced_name = replacedItem and replacedItem.name or "",
				replaced_rarity = replacedItem and replacedItem.rarity or "",
				primary_dps_label = primaryDpsLabel,
				primary_dps = primaryDps,
				full_dps = calcDelta(baseFull, newFull),
				combined_dps = calcDelta(baseComb, newComb),
				ehp = ehpDelta,
				life = lifeDelta,
				energy_shield = esDelta,
				tooltip_lines = tt.lines,
			})
		end

		if base.flask then
			local output = calcFunc({ toggleFlask = item })
			local header = "^7Activating this flask will give you:"
			buildSlotEntry("Flask", "Flask", nil, output, header)
		elseif base.charm then
			local output = calcFunc({ toggleCharm = item })
			local header = "^7Activating this charm will give you:"
			buildSlotEntry("Charm", "Charm", nil, output, header)
		else
			itemsTab:UpdateSockets()
			local compareSlots = { }
			local weaponSet = (build.calcsTab.mainEnv and build.calcsTab.mainEnv.weaponSet)
				or (itemsTab.activeItemSet and itemsTab.activeItemSet.weaponSet)
				or 1

			for slotName, slot in pairs(itemsTab.slots) do
				if itemsTab:IsItemValidForSlot(item, slotName)
					and not slot.inactive
					and (not slot.weaponSet or slot.weaponSet == weaponSet)
					and (slot.weaponSet or (slot.shown and slot.shown()))
				then
					table.insert(compareSlots, slot)
				end
			end

			if #compareSlots == 0 then
				return {
					ok = false,
					error = string.format("Nenhum slot compatível encontrado na build para '%s' (%s).", tostring(item.name or ""), tostring(item.type or "")),
				}
			end

			local isUnique = item.rarity == "UNIQUE" or item.rarity == "RELIC"
			local slotsData = { }
			for _, compareSlot in ipairs(compareSlots) do
				local selItem = itemsTab.items[compareSlot.selItemId]
				local output = calcFunc({ repSlotName = compareSlot.slotName, repItem = item ~= selItem and item or nil })
				local isSameUnique = isUnique and selItem and item.name == selItem.name
				table.insert(slotsData, {
					selItem = selItem,
					output = output,
					compareSlot = compareSlot,
					isSameUnique = isSameUnique,
				})
			end

			-- Sort best slots first (same priority as PoB2: empty, similar, FullDPS, CombinedDPS, TotalEHP)
			table.sort(slotsData, function(a, b)
				if a == b then return false end
				local aParams = {
					a.compareSlot.selItemId == 0 and 1 or 0,
					safeNumber(a.output.FullDPS),
					safeNumber(a.output.CombinedDPS),
					safeNumber(a.output.TotalEHP),
					a.compareSlot.label or "",
					a.compareSlot.slotName or "",
				}
				local bParams = {
					b.compareSlot.selItemId == 0 and 1 or 0,
					safeNumber(b.output.FullDPS),
					safeNumber(b.output.CombinedDPS),
					safeNumber(b.output.TotalEHP),
					b.compareSlot.label or "",
					b.compareSlot.slotName or "",
				}
				for i = 1, #aParams do
					if aParams[i] > bParams[i] then
						return true
					elseif aParams[i] < bParams[i] then
						return false
					end
				end
				return false
			end)

			-- Cap at top 10 slots so builds with 5-10 Jewel Sockets return ALL sockets for Upgrade Finder
			-- (the in-game '.' tooltip overlay still caps visual columns to slots[:2])
			local maxSlots = math.min(#slotsData, 10)
			for i = 1, maxSlots do
				local entry = slotsData[i]
				local compareSlot = entry.compareSlot
				local selItem = entry.selItem
				local header = string.format(
					"^7Equipping this item in %s will give you:%s",
					compareSlot.label or compareSlot.slotName,
					selItem and ("\n(replacing " .. (colorCodes[selItem.rarity] or "^7") .. selItem.name .. "^7)") or ""
				)
				buildSlotEntry(compareSlot.label or compareSlot.slotName, compareSlot.slotName, selItem, entry.output, header)
			end
		end

		return {
			ok = true,
			item = {
				name = item.name or "",
				title = item.title or "",
				base_name = item.baseName or "",
				type = item.type or "",
				rarity = item.rarity or "NORMAL",
				requirements = {
					level = item.requirements and item.requirements.level or 0,
					str = item.requirements and item.requirements.str or 0,
					dex = item.requirements and item.requirements.dex or 0,
					int = item.requirements and item.requirements.int or 0,
				},
				unsupported_mods = unsupportedMods,
			},
			slots = slotComparisons,
		}
	end)

	if not ok then
		return dkjson.encode({ ok = false, error = tostring(resultOrErr) })
	end
	return dkjson.encode(resultOrErr)
end

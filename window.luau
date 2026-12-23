-- Tern Color Palette: while this plugin is enabled, mirror its bundled themes
-- into Tern's themes folder so they appear in Appearance beside built-ins.
-- Disabling or removing the plugin removes only the files this plugin owns.

local theme_subfolder = "themes"

local function config_dir()
	local override = tern.getenv("TERN_CONFIG_DIR")
	if override and override ~= "" then
		return override
	end
	local os_name = tern.runtime.os
	local home = tern.getenv("HOME") or ""
	if os_name == "macos" then
		return home .. "/Library/Application Support/Tern"
	elseif os_name == "windows" then
		local appdata = tern.getenv("APPDATA")
		if appdata and appdata ~= "" then
			return appdata .. "\\Tern"
		end
		return home .. "\\AppData\\Roaming\\Tern"
	elseif os_name == "ios" then
		return nil
	end
	local xdg = tern.getenv("XDG_CONFIG_HOME")
	if xdg and xdg ~= "" then
		return xdg .. "/tern"
	end
	return home .. "/.config/tern"
end

local function join_path(dir, name)
	if dir:sub(-1) == "/" or dir:sub(-1) == "\\" then
		return dir .. name
	end
	if tern.runtime.os == "windows" then
		return dir .. "\\" .. name
	end
	return dir .. "/" .. name
end

local function get_owned()
	local ok, raw = pcall(tern.kv.get, "owned")
	if ok and type(raw) == "table" then
		return raw
	end
	return {}
end

local function save_owned(owned)
	tern.kv.set("owned", owned)
end

local function ensure_dir(dir)
	if tern.fs.exists(dir) then
		return true
	end
	local ok, err = pcall(tern.fs.mkdir, dir)
	return ok, err
end

local function bundled_files()
	local ok, names = pcall(tern.fs.list, theme_subfolder)
	if not ok then
		return nil, tostring(names)
	end
	local files = {}
	for _, name in ipairs(names) do
		if name:sub(-5) == ".json" then
			table.insert(files, name)
		end
	end
	return files
end

local function sync_themes()
	local base = config_dir()
	if not base then
		return
	end
	local dir = join_path(base, theme_subfolder)
	local dir_ok, dir_err = ensure_dir(dir)
	if not dir_ok then
		tern.log.warn("Tern Color Palette: cannot create themes folder: " .. tostring(dir_err))
		return
	end
	local files, list_err = bundled_files()
	if not files then
		tern.log.warn("Tern Color Palette: cannot list bundled themes: " .. tostring(list_err))
		return
	end

	local owned = get_owned()
	local dirty = false
	local wrote = 0
	local conflicts = 0
	local present = {}

	for _, file in ipairs(files) do
		present[file] = true
		local read_ok, content = pcall(tern.fs.read, theme_subfolder .. "/" .. file)
		if not read_ok then
			tern.log.warn("Tern Color Palette: cannot read " .. file .. ": " .. tostring(content))
		else
			local dst = join_path(dir, file)
			local exists = tern.fs.exists(dst)
			local is_owned = owned[file] == true
			if exists and not is_owned then
				conflicts = conflicts + 1
			else
				local needs_write = not exists
				if exists then
					local current_ok, current = pcall(tern.fs.read, dst)
					if not current_ok or current ~= content then
						needs_write = true
					end
				end
				if needs_write then
					local write_ok, write_err = pcall(tern.fs.write, dst, content)
					if write_ok then
						wrote = wrote + 1
						if not is_owned then
							owned[file] = true
							dirty = true
						end
					else
						tern.log.warn("Tern Color Palette: cannot write " .. file .. ": " .. tostring(write_err))
					end
				elseif not is_owned then
					owned[file] = true
					dirty = true
				end
			end
		end
	end

	local stale = {}
	for file in pairs(owned) do
		if not present[file] then
			table.insert(stale, file)
		end
	end
	for _, file in ipairs(stale) do
		local dst = join_path(dir, file)
		local remove_ok = true
		if tern.fs.exists(dst) then
			local ok, err = pcall(tern.fs.remove, dst)
			if not ok then
				remove_ok = false
				tern.log.warn("Tern Color Palette: cannot remove stale " .. file .. ": " .. tostring(err))
			end
		end
		if remove_ok then
			owned[file] = nil
			dirty = true
		end
	end

	if dirty then
		save_owned(owned)
	end
	if wrote > 0 then
		tern.log.info("Tern Color Palette: installed " .. wrote .. " theme files into " .. dir)
	end
	if conflicts > 0 then
		tern.log.warn("Tern Color Palette: skipped " .. conflicts .. " existing theme files it does not own")
	end
end

local function remove_owned_themes()
	local base = config_dir()
	if not base then
		return
	end
	local dir = join_path(base, theme_subfolder)
	local owned = get_owned()
	local removed = 0
	for file in pairs(owned) do
		local dst = join_path(dir, file)
		if tern.fs.exists(dst) then
			local ok, err = pcall(tern.fs.remove, dst)
			if ok then
				removed = removed + 1
				owned[file] = nil
			else
				tern.log.warn("Tern Color Palette: cannot remove " .. file .. ": " .. tostring(err))
			end
		else
			owned[file] = nil
		end
	end
	save_owned(owned)
	if removed > 0 then
		tern.log.info("Tern Color Palette: removed " .. removed .. " theme files from " .. dir)
	end
end

local function plugin_is_disabled(base, id)
	local ok, text = pcall(tern.fs.read, join_path(base, "settings.json"))
	if not ok then
		return false
	end
	local decoded, settings = pcall(tern.json.decode, text)
	if not decoded or type(settings) ~= "table" then
		return false
	end
	if settings.plugins == false then
		return true
	end
	local disabled = settings.plugins_disabled
	if type(disabled) == "table" then
		for _, value in ipairs(disabled) do
			if value == id then
				return true
			end
		end
	end
	return false
end

local function package_still_installed()
	local ok, present = pcall(tern.fs.exists, tern.plugin.dir .. "/plugin.toml")
	return ok and present
end

sync_themes()

tern.on("unload", function()
	local base = config_dir()
	if not base then
		return
	end
	local disabled = plugin_is_disabled(base, tern.plugin.id)
	local removed = not package_still_installed()
	if disabled or removed then
		remove_owned_themes()
	end
end)

-- Tern Color Palette: opt-in installer for themes ported from
-- dsh-opencode-palette. The bundle ships in this package's themes/ folder;
-- nothing enters Tern's theme picker until the user installs a set or a
-- single theme, and removing a theme deletes only files this plugin owns.

local PLUGIN_NAME = "Tern Color Palette"
local catalog = nil

local function load_catalog()
	if catalog then
		return catalog
	end
	local ok, text = pcall(tern.fs.read, "palettes.json")
	if not ok then
		return nil, tostring(text)
	end
	local decoded, data = pcall(tern.json.decode, text)
	if not decoded or type(data) ~= "table" or type(data.groups) ~= "table" then
		return nil, "palettes.json is missing or invalid"
	end
	catalog = data
	return catalog
end

local function require_catalog(cx)
	local data, err = load_catalog()
	if not data then
		cx:toast("error", PLUGIN_NAME .. ": cannot read its catalog", err)
	end
	return data
end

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

local function themes_dir()
	local base = config_dir()
	if not base then
		return nil
	end
	return join_path(base, "themes")
end

local function ensure_dir(dir)
	if tern.fs.exists(dir) then
		return true
	end
	local ok, err = pcall(tern.fs.mkdir, dir)
	return ok, err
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

local function find_theme(data, id)
	for _, group in ipairs(data.groups) do
		for _, theme in ipairs(group.themes) do
			if theme.id == id then
				return theme, group
			end
		end
	end
	return nil, nil
end

local function theme_state(theme, owned, dir)
	local all_exist = #theme.files > 0
	local all_owned = #theme.files > 0
	local any_exist = false
	local conflict = false
	for _, file in ipairs(theme.files) do
		local exists = tern.fs.exists(join_path(dir, file))
		local is_owned = owned[file] == true
		if exists then
			any_exist = true
		else
			all_exist = false
		end
		if not is_owned then
			all_owned = false
		end
		if exists and not is_owned then
			conflict = true
		end
	end
	return {
		installed = all_exist and all_owned,
		conflict = conflict,
		partial = any_exist and not (all_exist and all_owned),
	}
end

local function install_theme(theme, owned, dir)
	for _, file in ipairs(theme.files) do
		local path = join_path(dir, file)
		if tern.fs.exists(path) and owned[file] ~= true then
			return false, "conflict"
		end
	end
	for _, file in ipairs(theme.files) do
		local path = join_path(dir, file)
		if owned[file] ~= true or not tern.fs.exists(path) then
			local read_ok, content = pcall(tern.fs.read, "themes/" .. file)
			if not read_ok then
				return false, "read " .. file .. ": " .. tostring(content)
			end
			local write_ok, write_err = pcall(tern.fs.write, path, content)
			if not write_ok then
				return false, "write " .. file .. ": " .. tostring(write_err)
			end
			owned[file] = true
		end
	end
	return true, nil
end

local function remove_theme(theme, owned, dir)
	local removed = 0
	for _, file in ipairs(theme.files) do
		if owned[file] == true then
			local path = join_path(dir, file)
			if tern.fs.exists(path) then
				local ok, err = pcall(tern.fs.remove, path)
				if not ok then
					return false, tostring(err), removed
				end
				removed = removed + 1
			end
			owned[file] = nil
		end
	end
	return true, nil, removed
end

local function themes_in_groups(data, group_ids)
	local result = {}
	for _, group in ipairs(data.groups) do
		if not group_ids or group_ids[group.id] then
			for _, theme in ipairs(group.themes) do
				table.insert(result, theme)
			end
		end
	end
	return result
end

local function install_themes(cx, themes)
	local dir = themes_dir()
	if not dir then
		cx:toast("error", PLUGIN_NAME .. ": themes are not installable on this platform")
		return
	end
	local dir_ok, dir_err = ensure_dir(dir)
	if not dir_ok then
		cx:toast("error", PLUGIN_NAME .. ": cannot create the themes folder", tostring(dir_err))
		return
	end
	local owned = get_owned()
	local installed = 0
	local already = 0
	local conflicts = 0
	local failed = 0
	local first_error = nil
	for _, theme in ipairs(themes) do
		local state = theme_state(theme, owned, dir)
		if state.installed then
			already = already + 1
		elseif state.conflict then
			conflicts = conflicts + 1
		else
			local ok, err = install_theme(theme, owned, dir)
			if ok then
				installed = installed + 1
			elseif err == "conflict" then
				conflicts = conflicts + 1
			else
				failed = failed + 1
				first_error = first_error or err
			end
		end
	end
	save_owned(owned)
	if installed > 0 then
		cx:toast("success", "Installed " .. installed .. " themes", "Choose one in Settings > Appearance > Theme.")
	end
	if conflicts > 0 then
		cx:toast("warning", "Skipped " .. conflicts .. " themes", "A file with the same name already exists outside this pack.")
	end
	if failed > 0 then
		cx:toast("error", "Could not install " .. failed .. " themes", first_error)
	end
	if installed == 0 and conflicts == 0 and failed == 0 and already > 0 then
		cx:toast("info", "Those themes are already installed")
	end
end

local function remove_themes(cx, themes)
	local dir = themes_dir()
	if not dir then
		cx:toast("error", PLUGIN_NAME .. ": themes are not installed on this platform")
		return
	end
	local owned = get_owned()
	local removed_themes = 0
	local removed_files = 0
	local first_error = nil
	for _, theme in ipairs(themes) do
		local has_owned = false
		for _, file in ipairs(theme.files) do
			if owned[file] == true then
				has_owned = true
				break
			end
		end
		if has_owned then
			local ok, err, count = remove_theme(theme, owned, dir)
			removed_files = removed_files + count
			if ok then
				removed_themes = removed_themes + 1
			else
				first_error = first_error or err
			end
		end
	end
	save_owned(owned)
	if removed_themes > 0 then
		cx:toast("success", "Removed " .. removed_themes .. " themes", removed_files .. " theme files removed from Tern's themes folder.")
	elseif first_error then
		cx:toast("error", "Could not remove themes", first_error)
	else
		cx:toast("info", "This pack has no installed themes to remove")
	end
	if first_error and removed_themes > 0 then
		cx:toast("warning", "Some files could not be removed", first_error)
	end
end

local function install_all(cx)
	local data = require_catalog(cx)
	if not data then
		return
	end
	install_themes(cx, themes_in_groups(data, nil))
end

local function remove_all(cx)
	local data = require_catalog(cx)
	if not data then
		return
	end
	remove_themes(cx, themes_in_groups(data, nil))
end

local function install_group(cx, group_id)
	local data = require_catalog(cx)
	if not data then
		return
	end
	install_themes(cx, themes_in_groups(data, { [group_id] = true }))
end

local function remove_group(cx, group_id)
	local data = require_catalog(cx)
	if not data then
		return
	end
	remove_themes(cx, themes_in_groups(data, { [group_id] = true }))
end

local function toggle_theme(cx, id)
	local data = require_catalog(cx)
	if not data then
		return
	end
	local theme = find_theme(data, id)
	if not theme then
		cx:toast("error", PLUGIN_NAME .. ": unknown theme " .. tostring(id))
		return
	end
	local dir = themes_dir()
	if not dir then
		cx:toast("error", PLUGIN_NAME .. ": themes are not installable on this platform")
		return
	end
	local owned = get_owned()
	local state = theme_state(theme, owned, dir)
	if state.installed then
		local ok, err, removed = remove_theme(theme, owned, dir)
		save_owned(owned)
		if ok then
			cx:toast("success", "Removed " .. theme.title, removed .. " theme files removed.")
		else
			cx:toast("error", "Could not remove " .. theme.title, err)
		end
	elseif state.conflict then
		cx:toast("warning", theme.title .. " was not installed", "A theme file with this name already exists outside this pack.")
	else
		local dir_ok, dir_err = ensure_dir(dir)
		if not dir_ok then
			cx:toast("error", PLUGIN_NAME .. ": cannot create the themes folder", tostring(dir_err))
			return
		end
		local ok, err = install_theme(theme, owned, dir)
		save_owned(owned)
		if ok then
			cx:toast("success", "Installed " .. theme.title, "Choose it in Settings > Appearance > Theme.")
		else
			cx:toast("error", "Could not install " .. theme.title, tostring(err))
		end
	end
end

local function set_items(data, cx)
	local items = {}
	table.insert(items, {
		label = "Install all themes",
		detail = "Everything in this pack",
		group = "Sets",
		action = "install_all",
	})
	table.insert(items, {
		label = "Remove all installed themes",
		detail = "Only files this pack owns",
		group = "Sets",
		action = "remove_all",
	})
	for _, group in ipairs(data.groups) do
		table.insert(items, {
			label = "Install " .. group.title,
			detail = #group.themes .. " themes",
			group = "Sets",
			action = "install_group",
			group_id = group.id,
		})
		table.insert(items, {
			label = "Remove " .. group.title,
			detail = "Only files this pack owns",
			group = "Sets",
			action = "remove_group",
			group_id = group.id,
		})
	end
	local dir = themes_dir()
	local owned = get_owned()
	for _, group in ipairs(data.groups) do
		for _, theme in ipairs(group.themes) do
			local installed = false
			local detail = "Not installed — select to install"
			if dir then
				local state = theme_state(theme, owned, dir)
				installed = state.installed
				if state.installed then
					detail = "Installed — select to remove"
				elseif state.conflict then
					detail = "A file with this name already exists outside this pack"
				end
			end
			table.insert(items, {
				label = theme.title,
				detail = detail,
				group = group.title,
				current = installed,
				id = theme.id,
			})
		end
	end
	return items
end

local function manage_picker(cx)
	local data = require_catalog(cx)
	if not data then
		return
	end
	local items = set_items(data, cx)
	cx:pick({
		items = items,
		placeholder = "Tern Color Palette: install or remove themes",
		icon = "sparkle",
	}):next(function(item, _err, next_cx)
		if not item or not next_cx then
			return
		end
		if item.action == "install_all" then
			install_all(next_cx)
		elseif item.action == "remove_all" then
			remove_all(next_cx)
		elseif item.action == "install_group" then
			install_group(next_cx, item.group_id)
		elseif item.action == "remove_group" then
			remove_group(next_cx, item.group_id)
		elseif item.id then
			toggle_theme(next_cx, item.id)
		end
		-- Keep the manager open for another pick; Esc dismisses it.
		manage_picker(next_cx)
	end)
end

tern.command({
	id = "manage",
	title = "Manage themes…",
	description = "Install or remove Tern Color Palette themes in the Appearance picker.",
	group = PLUGIN_NAME,
	icon = "sparkle",
	run = function(cx)
		manage_picker(cx)
	end,
})

tern.command({
	id = "install-all",
	title = "Install all themes",
	description = "Copy all bundled themes into Tern's themes folder.",
	group = PLUGIN_NAME,
	icon = "sparkle",
	run = function(cx)
		install_all(cx)
	end,
})

tern.command({
	id = "remove-all",
	title = "Remove all installed themes",
	description = "Delete only the theme files this pack copied into Tern's themes folder.",
	group = PLUGIN_NAME,
	icon = "sparkle",
	run = function(cx)
		remove_all(cx)
	end,
})

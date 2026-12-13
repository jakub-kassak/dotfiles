-- Work around AeroSpace/macOS close-time focus race:
-- https://github.com/nikitabobko/AeroSpace/issues/1097
-- AeroSpace can report a visible window as focused while native focus remains
-- on another window of the closing app, parked on an inactive workspace.
local M = {}
local aerospace = '/opt/homebrew/bin/aerospace'
local pending, task, filter, inputTap
local timers, recent = {}, {}
local focusedId
local now = hs.timer.secondsSinceEpoch

local function cancel()
    pending = nil
    for _, timer in ipairs(timers) do timer:stop() end
    timers = {}
    if task then task:terminate(); task = nil end
    if inputTap then inputTap:stop() end
end

local function remember(win)
    if not win then return end
    local id, app = win:id(), win:application()
    if not id or not app then return end
    -- macOS may omit windowUnfocused when the focused window is destroyed.
    if focusedId and recent[focusedId] then recent[focusedId].time = now() end
    focusedId = id
    recent[id] = { pid = app:pid(), time = now() }
end

local function check(request)
    if pending ~= request then return end
    -- Query only IDs/workspaces; never interpolate window titles or app names.
    local command = string.format([[
%s list-workspaces --focused --format 'WS %%{workspace}' &&
%s list-windows --focused --format 'FOCUS %%{window-id}' &&
%s list-windows --all --format 'WIN %%{window-id} %%{workspace}'
]], aerospace, aerospace, aerospace)
    task = hs.task.new('/bin/sh', function(code, output)
        if pending ~= request then return end
        task = nil
        if code ~= 0 then return end
        local ws = output:match('WS ([^\r\n]+)')
        local targetId = tonumber(output:match('FOCUS (%d+)'))
        local workspaces = {}
        for id, workspace in output:gmatch('WIN (%d+) ([^\r\n]+)') do
            workspaces[tonumber(id)] = workspace
        end
        if not ws or not targetId or workspaces[targetId] ~= ws then return end
        if request.workspace and request.workspace ~= ws then cancel(); return end
        request.workspace = ws
        local app = hs.application.frontmostApplication()
        local actual = hs.window.focusedWindow()
        local actualId = actual and actual:id()
        -- A legitimate app change, dialog, or a window on this workspace wins.
        if not app or app:pid() ~= request.pid then cancel(); return end
        if actualId and (not workspaces[actualId] or workspaces[actualId] == ws) then
            cancel(); return
        end
        if aerospaceSwitcher and aerospaceSwitcher.isOpen then cancel(); return end
        local target = hs.window.get(targetId)
        if target then target:focus() end
    end, { '-c', command })
    task:start()
end

function M.stop()
    cancel()
    if filter then filter:unsubscribeAll(); filter:delete(); filter = nil end
    recent = {}
    focusedId = nil
end

function M.start()
    M.stop()
    inputTap = hs.eventtap.new({ hs.eventtap.event.types.keyDown,
        hs.eventtap.event.types.leftMouseDown, hs.eventtap.event.types.rightMouseDown,
        hs.eventtap.event.types.otherMouseDown, hs.eventtap.event.types.scrollWheel }, function()
        cancel()
        return false
    end)
    filter = hs.window.filter.new(false):setDefaultFilter({})
    filter:subscribe(hs.window.filter.windowFocused, remember)
    filter:subscribe(hs.window.filter.windowUnfocused, function(win)
        local id = win:id()
        if not id then return end
        if recent[id] then recent[id].time = now() end
        if focusedId == id then focusedId = nil end
    end)
    filter:subscribe(hs.window.filter.windowDestroyed, function(win)
        local id = win:id()
        if not id then return end
        local previous = recent[id]
        recent[id] = nil
        if not previous or (focusedId ~= id and now() - previous.time > 1) then return end
        cancel()
        local request = { pid = previous.pid }
        pending = request
        inputTap:start()
        for _, delay in ipairs({ 0.15, 0.4, 0.8 }) do
            table.insert(timers, hs.timer.doAfter(delay, function()
                if not task then check(request) end
            end))
        end
        table.insert(timers, hs.timer.doAfter(1.1, cancel))
    end)
    remember(hs.window.focusedWindow())
    return M
end

return M

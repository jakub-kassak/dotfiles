-- Cmd+G checks the selection (or clipboard) in the writing HUD.
require("hs.ipc")
grammarChecker = require("grammar_checker").setup()

-- Caps Lock + T arrives as F19 from the existing Karabiner layer.
correctTitleCase = require("correct_title_case")
aerospaceSwitcher = require("aerospace_switcher")
aerospaceFocusOnClose = require("aerospace_focus_on_close").start()

local previousShutdown = hs.shutdownCallback
hs.shutdownCallback = function()
    aerospaceFocusOnClose.stop()
    grammarChecker.shutdown()
    if previousShutdown then previousShutdown() end
end

hs.alert.show("Hammerspoon config loaded ✓")

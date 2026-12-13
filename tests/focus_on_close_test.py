"""Live macOS regression: requires AeroSpace, Hammerspoon IPC and running WezTerm.
Run on a workspace with a non-WezTerm window and a WezTerm window elsewhere.
Creates and closes only a disposable terminal; restores original native focus.
"""
import json
import subprocess as sp
import sys
import time

A = '/opt/homebrew/bin/aerospace'
W = '/Applications/WezTerm.app/Contents/MacOS/wezterm'

def run(*args):
    return sp.check_output(args, text=True).strip()

def native():
    return int(run('hs', '-c', 'local w=hs.window.focusedWindow();return w and w:id() or 0').splitlines()[-1])

def windows():
    return json.loads(run(A, 'list-windows', '--all', '--json'))

original = native()
original_workspace = run(A, 'list-workspaces', '--focused')
outside = [int(line.split()[0]) for line in run(A, 'list-windows', '--all', '--format', '%{window-id} %{workspace}').splitlines() if line.split()[1] != original_workspace]
switch_target = outside[0] if outside else None
pane = None
try:
    before = {w['window-id'] for w in windows()}
    pane = run(W, 'cli', 'spawn', '--new-window', '--cwd', '/tmp', '/bin/zsh', '-f')
    time.sleep(2)
    created = [w['window-id'] for w in windows() if w['window-id'] not in before]
    assert len(created) == 1, created
    run(A, 'focus', '--window-id', str(created[0]))
    time.sleep(.5)
    assert native() == created[0], 'Test terminal did not receive focus'
    if '--background' in sys.argv:
        run('hs', '-c', f'hs.window.get({original}):focus()')
        time.sleep(.2)
        run(W, 'cli', 'kill-pane', '--pane-id', pane)
    else:
        run('hs', '-c', 'hs.eventtap.keyStroke({"ctrl"},"d",0)')
    if '--switch-away' in sys.argv:
        # An explicit workspace switch must take precedence over recovery.
        run(A, 'focus', '--window-id', str(switch_target))
    time.sleep(1.3)
    assert created[0] not in {w['window-id'] for w in windows()}, 'Terminal did not close'
    expected = json.loads(run(A, 'list-windows', '--focused', '--json'))[0]['window-id']
    actual = native()
    if '--switch-away' in sys.argv:
        assert actual == switch_target, 'Recovery overrode intentional workspace switch'
    if '--background' in sys.argv:
        assert actual == original, 'Background closure stole focus'
    print(f'AeroSpace focus={expected}; macOS focus={actual}')
    assert (actual != expected) if '--expect-bug' in sys.argv else (actual == expected)
    print('PASS')
finally:
    if pane:
        sp.run([W, 'cli', 'kill-pane', '--pane-id', pane], capture_output=True)
    run('hs', '-c', f'local w=hs.window.get({original});if w then w:focus() end')

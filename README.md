# Claude Control v1

Type what you want done, and Claude takes control of your mouse and keyboard to do it.

**Emergency stop: press `CTRL + 7` at any time.** Slamming the mouse into a screen corner also stops it.

## Install

### Linux
```bash
bash install.sh
```
Then open **Claude Pilot** from your app menu, or run `claude-pilot`.
Mouse/keyboard control only works on an **X11** session (on Wayland, pick an "Xorg" session at the login screen).
Uninstall: `bash uninstall.sh` (add `--all` to also delete your saved key).

### Windows
Install Python 3.10+ (tick "Add to PATH"), then double-click `build.bat`. Your program is `dist\ClaudePilot.exe`.

### macOS
Run `./build.sh`. Grant Accessibility and Screen Recording permission on first run.

## Signing in
On first start it asks you to either:
1. **Paste an API key** from https://platform.claude.com/settings/keys (optionally saved for next time), or
2. **Sign in with Claude** in your browser (a Claude Console account). The Linux installer sets up the `ant` sign-in tool for you; on Windows the app offers to download it; on macOS run `brew install anthropics/tap/ant`.

This uses the Claude API, which is billed separately from a claude.ai Pro/Max subscription.
Each request costs money, and screenshots add up on long tasks.

## Warning
This controls your real computer. Watch it while it works and keep a finger near `CTRL + 7`.

#!/usr/bin/env bash
# Removes Claude Pilot. Your saved API key is kept unless you add --all.
rm -rf "$HOME/.local/share/claude-pilot"
rm -f "$HOME/.local/bin/claude-pilot" "$HOME/.local/share/applications/claude-pilot.desktop"
[ "$1" = "--all" ] && rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/claude-pilot"
echo "Claude Pilot removed."

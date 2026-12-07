#!/usr/bin/env bash
# Claude Pilot - Linux installer. Run:  bash install.sh
set -e

APP_DIR="$HOME/.local/share/claude-pilot"
BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="$HOME/.local/share/applications"
SRC_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "== Installing Claude Pilot =="

# --- System packages (needs sudo once) ---
# Prefer the distro's Python
if [ -x /usr/bin/python3 ]; then PY=/usr/bin/python3; else PY=python3; fi
need_pkgs=""
command -v "$PY" >/dev/null || need_pkgs="python3"
"$PY" -c "import venv, ensurepip" 2>/dev/null || need_pkgs="$need_pkgs venv"

if [ -n "$need_pkgs" ]; then
  echo "Installing system packages (you may be asked for your password)..."
  if command -v apt-get >/dev/null; then
    sudo apt-get update && sudo apt-get install -y python3 python3-venv
  elif command -v dnf >/dev/null; then
    sudo dnf install -y python3
  elif command -v pacman >/dev/null; then
    sudo pacman -S --needed --noconfirm python
  elif command -v zypper >/dev/null; then
    sudo zypper install -y python3
  else
    echo "Please install Python 3, and python3-venv with your package manager, then re-run."
    exit 1
  fi
fi

# --- App files + private Python environment ---
mkdir -p "$APP_DIR" "$BIN_DIR" "$DESKTOP_DIR"
cp "$SRC_DIR/pilot.py" "$APP_DIR/pilot.py"
[ -x "$APP_DIR/venv/bin/python" ] || "$PY" -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install -q --upgrade pip setuptools wheel
"$APP_DIR/venv/bin/pip" install -q anthropic pyautogui pynput pillow mss

# --- `claude-pilot` command ---
cat > "$BIN_DIR/claude-pilot" <<LAUNCH
#!/usr/bin/env bash
exec "$APP_DIR/venv/bin/python" "$APP_DIR/pilot.py" "\$@"
LAUNCH
chmod +x "$BIN_DIR/claude-pilot"

# --- App-menu entry (opens in a terminal) ---
cat > "$DESKTOP_DIR/claude-pilot.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Claude Pilot
Comment=Let Claude control your mouse and keyboard (CTRL+7 to stop)
Exec=$BIN_DIR/claude-pilot
Icon=input-mouse
Terminal=true
Categories=Utility;
DESK
command -v update-desktop-database >/dev/null && update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true

echo
echo "Installed!"
echo "  Start it: open 'Claude Pilot' from your app menu, or type:  claude-pilot"
case ":$PATH:" in *":$BIN_DIR:"*) ;; *)
  echo "  (Open a new terminal first so the 'claude-pilot' command is found.)";;
esac

if [ "${XDG_SESSION_TYPE}" = "wayland" ]; then
  echo
  echo "WARNING: You're on a Wayland desktop. Mouse/keyboard control and the CTRL+7"
  echo "stop key only work on X11. Log out, click the gear icon on the login screen,"
  echo "and pick an 'Xorg' / 'X11' session (e.g. 'Ubuntu on Xorg'), then log back in."
fi

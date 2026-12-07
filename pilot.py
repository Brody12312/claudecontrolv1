"""
Claude Pilot - type a request, Claude drives your mouse and keyboard to do it.
EMERGENCY STOP: press CTRL + 7 at any time (kills the program instantly).
"""
import base64
import getpass
import io
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import anthropic
import mss
import types
# pyautogui loads an optional debugging helper (mouseinfo) that quits the program when
# tkinter is missing. We don't use it, so give it an empty stand-in.
sys.modules.setdefault("mouseinfo", types.ModuleType("mouseinfo"))
import pyautogui
from PIL import Image
from pynput import keyboard

MODEL = "claude-opus-5-5"
MAX_LONG_EDGE = 1568  # screenshots are shrunk to this; Claude's coordinates are scaled back

pyautogui.FAILSAFE = True  # slamming the mouse into a screen corner also stops it
pyautogui.PAUSE = 0.05


# ---------------- CTRL + 7 kill switch ----------------
def start_kill_switch():
    ctrl_down = {"v": False}
    CTRL = {keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.ctrl_r}

    def is_seven(key):
        if getattr(key, "char", None) == "7":
            return True
        return getattr(key, "vk", None) in (0x37, 0x67, 55)  # '7' / numpad 7

    def on_press(key):
        if key in CTRL:
            ctrl_down["v"] = True
        elif ctrl_down["v"] and is_seven(key):
            print("\n\n[CTRL+7] Emergency stop. Exiting.", flush=True)
            os._exit(0)

    def on_release(key):
        if key in CTRL:
            ctrl_down["v"] = False

    listener = keyboard.Listener(on_press=on_press, on_release=on_release)
    listener.daemon = True
    listener.start()


# ---------------- Screen helpers ----------------
SCREEN_W, SCREEN_H = pyautogui.size()
SCALE = min(1.0, MAX_LONG_EDGE / max(SCREEN_W, SCREEN_H))


def screenshot_b64():
    with mss.mss() as sct:
        mon = sct.monitors[1]  # primary screen
        raw = sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    if img.size != (SCREEN_W, SCREEN_H):  # HiDPI: match pyautogui's coordinate space
        img = img.resize((SCREEN_W, SCREEN_H))
    if SCALE < 1.0:
        img = img.resize((int(SCREEN_W * SCALE), int(SCREEN_H * SCALE)))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def to_screen(coord):
    x, y = coord
    return int(x / SCALE), int(y / SCALE)


KEY_MAP = {
    "return": "enter", "enter": "enter", "super": "win", "cmd": "win", "meta": "win",
    "escape": "esc", "page_up": "pageup", "page_down": "pagedown",
    "arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right",
    "backspace": "backspace", "delete": "delete", "control": "ctrl",
}


def keys_of(combo):
    return [KEY_MAP.get(k.strip().lower(), k.strip().lower()) for k in combo.split("+") if k.strip()]


class held:
    """Hold modifier keys (e.g. 'ctrl+shift') during a click/scroll."""
    def __init__(self, mods):
        self.keys = keys_of(mods) if mods else []
    def __enter__(self):
        for k in self.keys:
            pyautogui.keyDown(k)
    def __exit__(self, *a):
        for k in reversed(self.keys):
            pyautogui.keyUp(k)


# ---------------- Run one action ----------------
def run_action(name, inp):
    """Returns None for 'OK', or an image (base64 PNG) for screenshot."""
    if name == "screenshot":
        return screenshot_b64()
    if name in ("left_click", "right_click", "middle_click", "double_click", "triple_click"):
        if inp.get("coordinate"):
            pyautogui.moveTo(*to_screen(inp["coordinate"]))
        button = {"right_click": "right", "middle_click": "middle"}.get(name, "left")
        clicks = {"double_click": 2, "triple_click": 3}.get(name, 1)
        with held(inp.get("text")):
            pyautogui.click(button=button, clicks=clicks, interval=0.08)
    elif name == "left_click_drag":
        pyautogui.moveTo(*to_screen(inp["start_coordinate"]))
        with held(inp.get("text")):
            pyautogui.dragTo(*to_screen(inp["coordinate"]), duration=0.4, button="left")
    elif name == "mouse_move":
        pyautogui.moveTo(*to_screen(inp["coordinate"]))
    elif name == "left_mouse_down":
        pyautogui.mouseDown()
    elif name == "left_mouse_up":
        pyautogui.mouseUp()
    elif name == "cursor_position":
        x, y = pyautogui.position()
        return f"x={int(x * SCALE)}, y={int(y * SCALE)}"
    elif name == "scroll":
        if inp.get("coordinate"):
            pyautogui.moveTo(*to_screen(inp["coordinate"]))
        amt = int(inp.get("scroll_amount", 3))
        d = inp.get("scroll_direction", "down")
        with held(inp.get("text")):
            if d in ("up", "down"):
                pyautogui.scroll(amt * 120 * (1 if d == "up" else -1))
            else:
                pyautogui.hscroll(amt * 120 * (1 if d == "right" else -1))
    elif name == "type":
        pyautogui.write(inp["text"], interval=0.01)
    elif name == "key":
        for _ in range(int(inp.get("repeat", 1))):
            pyautogui.hotkey(*keys_of(inp["text"]))
    elif name == "hold_key":
        ks = keys_of(inp["text"])
        for k in ks:
            pyautogui.keyDown(k)
        time.sleep(float(inp.get("duration", 1)))
        for k in reversed(ks):
            pyautogui.keyUp(k)
    elif name == "wait":
        time.sleep(float(inp.get("duration", 1)))
    else:
        raise ValueError(f"Unknown action: {name}")
    return "OK"



# ---------------- Sign-in ----------------
if os.name == "nt":
    CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / "ClaudePilot"
else:
    CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "claude-pilot"
CONFIG_FILE = CONFIG_DIR / "config.json"


def load_saved_key():
    try:
        return json.loads(CONFIG_FILE.read_text()).get("api_key")
    except Exception:
        return None


def save_key(key):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps({"api_key": key}))
    try:
        os.chmod(CONFIG_FILE, 0o600)  # only you can read it
    except OSError:
        pass


def forget_key():
    try:
        CONFIG_FILE.unlink()
    except FileNotFoundError:
        pass


def try_client(api_key=None):
    """Returns a working client, or None. models.list() is free and checks the credential."""
    try:
        client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
        client.models.list(limit=1)
        return client
    except anthropic.APIConnectionError:
        print("  Can't reach the Claude API - check your internet connection.")
        return None
    except Exception:
        return None


ANT_VERSION = "2.16.0"  # from https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
ANT_DIR = CONFIG_DIR / "bin"
ANT_LOCAL = ANT_DIR / ("ant.exe" if os.name == "nt" else "ant")


def find_ant():
    """Finds Anthropic's `ant` CLI (and not Apache Ant, which has the same name)."""
    candidates = [str(ANT_LOCAL), shutil.which("ant"), str(Path.home() / "go" / "bin" / "ant"),
                  str(Path.home() / ".local" / "bin" / "ant")]
    for c in candidates:
        if c and os.path.exists(c):
            try:
                out = subprocess.run([c, "auth", "status"], capture_output=True, text=True, timeout=15)
                if "Credentials" in out.stdout or "auth" in out.stdout.lower():
                    return c
            except Exception:
                pass
    return None


def install_ant():
    """Downloads Anthropic's official `ant` release into Claude Pilot's own folder (no sudo)."""
    import platform, tarfile, urllib.request, zipfile
    machine = platform.machine().lower()
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(machine)
    if sys.platform.startswith("linux") and arch:
        name = f"ant_{ANT_VERSION}_linux_{arch}.tar.gz"
    elif os.name == "nt" and arch:
        name = f"ant_{ANT_VERSION}_windows_{arch}.zip"
    else:
        return None
    url = f"https://github.com/anthropics/anthropic-cli/releases/download/v{ANT_VERSION}/{name}"
    print(f"  Downloading {url} ...")
    try:
        ANT_DIR.mkdir(parents=True, exist_ok=True)
        data = urllib.request.urlopen(url, timeout=120).read()
        member = ANT_LOCAL.name
        if name.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                ANT_LOCAL.write_bytes(z.read(member))
        else:
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
                ANT_LOCAL.write_bytes(t.extractfile(member).read())
        os.chmod(ANT_LOCAL, 0o755)
        print("  Installed the `ant` sign-in tool.")
        return str(ANT_LOCAL)
    except Exception as e:
        print(f"  Couldn't install it automatically: {e}")
        return None


def browser_login():
    ant = find_ant()
    if not ant and (sys.platform.startswith("linux") or os.name == "nt"):
        print("\n  Browser sign-in needs Anthropic's small `ant` sign-in tool.")
        if input("  Download and install it now? [Y/n] ").strip().lower() != "n":
            ant = install_ant()
    if not ant:
        print("""
  Browser sign-in needs Anthropic's `ant` command-line tool, which isn't installed.
  Install it, then choose this option again:
    - Linux / WSL: follow https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
    - macOS:       brew install anthropics/tap/ant
    - With Go:     go install github.com/anthropics/anthropic-cli/v2/cmd/ant@latest
  Or pick option 1 and paste an API key instead.""")
        return None
    print("\n  A browser tab will open. Sign in, pick your organization, and approve.")
    print("  (If no browser opens, copy the link it prints into one.)\n")
    subprocess.run([ant, "auth", "login"])
    client = try_client()
    if client:
        print("\n  Signed in!")
    else:
        print("\n  Sign-in didn't work. Try again, or use an API key.")
    return client


def sign_in():
    # 1. A key in the environment, 2. a key saved earlier, 3. an existing browser sign-in
    if os.environ.get("ANTHROPIC_API_KEY"):
        c = try_client()
        if c:
            return c
        print("  The ANTHROPIC_API_KEY set on this computer doesn't work.")
    saved = load_saved_key()
    if saved:
        c = try_client(saved)
        if c:
            print("  Signed in with your saved API key.  (type 'logout' to remove it)")
            return c
        print("  Your saved API key no longer works.")
        forget_key()
    if find_ant():
        c = try_client()
        if c:
            print("  Signed in with your Claude Console account.")
            return c

    while True:
        print("""
  How do you want to sign in?
    1) Paste an API key       (create one at https://platform.claude.com/settings/keys)
    2) Sign in with Claude    (opens your browser - Claude Console account)
    3) Quit
  Note: this uses the Claude API, which is billed separately from a
  claude.ai Pro/Max subscription.""")
        choice = input("  Choose 1, 2 or 3 > ").strip()
        if choice == "1":
            key = getpass.getpass("  Paste your API key (hidden): ").strip()
            if not key:
                continue
            c = try_client(key)
            if c:
                if input("  Key works! Save it for next time? [Y/n] ").strip().lower() != "n":
                    save_key(key)
                    print(f"  Saved to {CONFIG_FILE}")
                return c
            print("  That key didn't work. Check it and try again.")
        elif choice == "2":
            c = browser_login()
            if c:
                return c
        elif choice == "3":
            sys.exit(0)


# ---------------- Agent loop ----------------
SYSTEM = (
    "You control the user's real computer (mouse and keyboard) to complete their request. "
    "Take a screenshot first, act, and take screenshots to check your work. "
    "Never enter passwords, payment details, or make purchases; never delete files or send "
    "messages/emails unless the user explicitly asked. When done, reply with a one-line summary."
)


def run_task(client, task):
    messages = [{"role": "user", "content": task}]
    while True:
        resp = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM,
            output_config={"effort": "medium"},
            tools=[{"type": "computer_toolset_20260801", "configs": {"zoom": {"enabled": False}}}],
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=messages,
        )
        if resp.stop_reason == "refusal":
            print("Claude declined this request.")
            return
        messages.append({"role": "assistant", "content": resp.content})

        results = []
        for block in resp.content:
            if block.type == "text" and block.text.strip():
                print(f"Claude: {block.text.strip()}")
            elif block.type == "tool_use":
                print(f"  -> {block.name} {block.input if block.input else ''}")
                try:
                    out = run_action(block.name, block.input or {})
                    if block.name == "screenshot":
                        content = [{"type": "image", "source": {
                            "type": "base64", "media_type": "image/png", "data": out}}]
                    else:
                        content = out
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "toolset_name": "computer", "content": content})
                except Exception as e:
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "toolset_name": "computer", "content": f"Error: {e}",
                                    "is_error": True})

        if not results:  # no more actions -> finished
            return
        messages.append({"role": "user", "content": results})


def main():
    os.system("title Claude Pilot" if os.name == "nt" else "")
    if os.environ.get("XDG_SESSION_TYPE") == "wayland":
        print("WARNING: Wayland desktop detected. Mouse/keyboard control and CTRL+7 only")
        print("work on X11. Log in with an 'Xorg'/'X11' session for this to work.\n")
    start_kill_switch()
    print("=" * 60)
    print("  CLAUDE PILOT - Claude will control your mouse & keyboard")
    print("  EMERGENCY STOP: press  CTRL + 7  at any time")
    print("=" * 60)
    client = sign_in()
    print("\n  Type what you want done. Commands: 'logout', 'exit'.")
    while True:
        try:
            task = input("\nWhat should I do? > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not task:
            continue
        if task.lower() in ("exit", "quit"):
            break
        if task.lower() == "logout":
            forget_key()
            print("Saved API key removed. (For a browser sign-in, run: ant auth logout)")
            client = sign_in()
            continue
        try:
            run_task(client, task)
        except pyautogui.FailSafeException:
            print("Stopped (mouse hit a screen corner).")
        except anthropic.AuthenticationError:
            print("Your sign-in stopped working. Type 'logout' to sign in again.")
        except anthropic.APIStatusError as e:
            print(f"API error {e.status_code}: {e.message}")
        except anthropic.APIConnectionError:
            print("Could not reach the Claude API - check your internet connection.")
        print("Done.")


if __name__ == "__main__":
    main()

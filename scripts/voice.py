#!/usr/bin/env python3
"""voice-replies: Claude Code reads its replies aloud with a natural offline voice.

Hooks:   voice.py session-start | hook-stop | hook-prompt     (JSON on stdin)
Command: voice.py here | all | off | on | stop | again [N] | voice [NAME] | status | install

Only the Python standard library is used here; the voice engine itself
(Kokoro) lives in its own virtual environment under the plugin data folder.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "voice-replies"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir())
PIDFILE = RUNTIME / "voice-replies.pid"
MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL_FILES = ["kokoro-v1.0.onnx", "voices-v1.0.bin"]
VOICES = {
    "af_heart": "American female (default)", "af_bella": "American female",
    "am_michael": "American male", "am_fenrir": "American male",
    "bf_emma": "British female", "bm_george": "British male",
}
PLAYERS = [["pw-play"], ["paplay"], ["afplay"], ["aplay", "-q"]]
IS_WIN = os.name == "nt"
SUPPORT_URL = "https://buymeacoffee.com/YOUR_HANDLE"  # set before publishing
THANKS_AT = 100  # spoken replies before the one-time thank-you message


def spawn(cmd, **kw):
    """Start a process fully detached from Claude Code (survives the hook exiting)."""
    if IS_WIN:
        kw["creationflags"] = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                               | subprocess.CREATE_NO_WINDOW)
    else:
        kw["start_new_session"] = True
    kw.setdefault("stdin", subprocess.DEVNULL)
    kw.setdefault("stdout", subprocess.DEVNULL)
    kw.setdefault("stderr", subprocess.DEVNULL)
    return subprocess.Popen(cmd, **kw)


def kill_tree(pid: int):
    if IS_WIN:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(pid, signal.SIGTERM)
        except OSError:
            pass


def alive(pid: int) -> bool:
    if IS_WIN:  # os.kill(pid, 0) would terminate the process on Windows
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


# ---------- paths and state ----------

def data_dir() -> Path:
    d = os.environ.get("CLAUDE_PLUGIN_DATA")
    if d:
        return Path(d)
    try:
        return Path((CONFIG / "datadir").read_text().strip())
    except OSError:
        return Path.home() / ".local" / "share" / "voice-replies"


def venv_python(data: Path) -> Path:
    win = data / "venv" / "Scripts" / "python.exe"
    return win if win.exists() else data / "venv" / "bin" / "python"


def ready(data: Path) -> bool:
    return (data / "ready").exists()


def flag(name: str) -> Path:
    return CONFIG / name


def session_id(payload=None) -> str:
    sid = (payload or {}).get("session_id") or os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    return "" if sid.startswith("${") else sid


def player():
    if IS_WIN:
        return ["winsound"]  # built into Python on Windows; engine.py handles it
    for p in PLAYERS:
        if shutil.which(p[0]):
            return p
    return None


# ---------- speech process control ----------

def stop_speech(only_session: str = ""):
    try:
        pid, owner = (PIDFILE.read_text().split() + [""])[:2]
    except (OSError, ValueError):
        return
    if only_session and owner and owner != only_session:
        return
    try:
        kill_tree(int(pid))
    except ValueError:
        pass
    PIDFILE.unlink(missing_ok=True)


def start_speech(text: str, sid: str):
    data = data_dir()
    if not ready(data):
        return "The voice is still being installed. Try again in a minute."
    play = player()
    if not play:
        return "No audio player found (need pw-play, paplay, aplay or afplay)."
    fd, path = tempfile.mkstemp(prefix="voice-replies-", suffix=".txt", dir=RUNTIME)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    stop_speech()
    voice = "af_heart"
    try:
        voice = flag("voice").read_text().strip() or voice
    except OSError:
        pass
    p = spawn([str(venv_python(data)), str(ROOT / "scripts" / "engine.py"),
               path, str(data), voice, json.dumps(play)])
    PIDFILE.write_text(f"{p.pid} {sid}")
    return None


# ---------- reading the transcript ----------

def is_tts_command(content: str) -> bool:
    return bool(re.match(r"<bash-input>\s*tts\b", content)) or bool(
        re.search(r"<command-name>/?(voice-replies:)?tts</command-name>", content))


def replies(transcript: str):
    """Return (list of final answers oldest->newest, newest_turn_is_tts_command)."""
    turns = []  # [skip, parts]
    try:
        f = open(transcript, encoding="utf-8")
    except OSError:
        return [], False
    with f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            content = (e.get("message") or {}).get("content")
            if e.get("type") == "user":
                if isinstance(content, str):
                    if content.startswith(("<bash-stdout>", "<bash-stderr>", "<local-command")):
                        continue
                    if e.get("isMeta") and not is_tts_command(content):
                        continue
                    turns.append([is_tts_command(content), []])
                elif isinstance(content, list) and not e.get("isMeta") and any(
                        isinstance(c, dict) and c.get("type") == "text" for c in content):
                    text = " ".join(c.get("text", "") for c in content if isinstance(c, dict))
                    turns.append([is_tts_command(text), []])
            elif e.get("type") == "assistant" and turns and isinstance(content, list):
                for c in content:
                    if not isinstance(c, dict):
                        continue
                    if c.get("type") == "tool_use":
                        turns[-1][1] = []  # keep only the text after the last tool call
                    elif c.get("type") == "text" and c.get("text", "").strip():
                        turns[-1][1].append(c["text"])
    real = ["\n\n".join(p) for skip, p in turns if not skip and p]
    return real, bool(turns) and turns[-1][0]


def find_transcript(sid: str):
    if not sid:
        return None
    hits = sorted((Path.home() / ".claude" / "projects").glob(f"*/{sid}.jsonl"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    return str(hits[0]) if hits else None


# ---------- install ----------

def install(data: Path, log=print):
    data.mkdir(parents=True, exist_ok=True)
    py = venv_python(data)
    if not py.exists() or subprocess.run([str(py), "-c", "import kokoro_onnx, soundfile"],
                                         capture_output=True).returncode != 0:
        uv = shutil.which("uv") or next((str(p) for p in [
            Path.home() / ".local/bin/uv", Path.home() / ".cargo/bin/uv"] if p.exists()), None)
        if uv:
            log("Creating Python environment with uv...")
            subprocess.run([uv, "venv", "-q", "--allow-existing", "--python", "3.12", str(data / "venv")], check=True)
            py = venv_python(data)
            subprocess.run([uv, "pip", "install", "-q", "--python", str(py), "kokoro-onnx", "soundfile"], check=True)
        else:
            ok = sys.version_info[:2] >= (3, 10) and sys.version_info[:2] <= (3, 13)
            if not ok:
                raise RuntimeError(
                    "Python 3.10-3.13 or 'uv' is needed. Install uv with:\n"
                    "  curl -LsSf https://astral.sh/uv/install.sh | sh\nthen run:  tts install")
            log("Creating Python environment...")
            subprocess.run([sys.executable, "-m", "venv", str(data / "venv")], check=True)
            py = venv_python(data)
            subprocess.run([str(py), "-m", "pip", "install", "-q", "kokoro-onnx", "soundfile"], check=True)
    for name in MODEL_FILES:
        dest = data / name
        if dest.exists() and dest.stat().st_size > 1_000_000:
            continue
        log(f"Downloading {name}...")
        for attempt in range(5):
            try:
                urllib.request.urlretrieve(MODEL_URL + name, str(dest) + ".part")
                os.replace(str(dest) + ".part", dest)
                break
            except OSError:
                if attempt == 4:
                    raise
                time.sleep(3)
    (data / "ready").write_text(time.strftime("%Y-%m-%d %H:%M"))
    log("Voice installed.")


def background_install(data: Path):
    """Start install in the background unless one is already running."""
    lock = data / "installing"
    data.mkdir(parents=True, exist_ok=True)
    try:
        if alive(int(lock.read_text())):
            return False  # still running
    except (OSError, ValueError):
        pass
    p = spawn([sys.executable, __file__, "install", "--quiet"],
              stdout=open(data / "install.log", "w"), stderr=subprocess.STDOUT,
              env={**os.environ, "CLAUDE_PLUGIN_DATA": str(data)})
    lock.write_text(str(p.pid))
    return True


def link_cli():
    """Put a `tts` command on PATH so `! tts here` works in any pane."""
    if IS_WIN:
        return True  # symlinks need admin rights on Windows; the plugin's bin/ and /voice-replies:tts cover it
    bindir = Path.home() / ".local" / "bin"
    target = ROOT / "bin" / "tts"
    link = bindir / "tts"
    try:
        bindir.mkdir(parents=True, exist_ok=True)
        if link.is_symlink() or not link.exists():
            if not (link.is_symlink() and Path(os.readlink(link)) == target):
                link.unlink(missing_ok=True)
                link.symlink_to(target)
            return True
    except OSError:
        pass
    return False  # a different `tts` program already exists; leave it alone


# ---------- hooks ----------

def hook_payload():
    try:
        return json.load(sys.stdin)
    except ValueError:
        return {}


def session_start():
    hook_payload()
    data = data_dir()
    CONFIG.mkdir(parents=True, exist_ok=True)
    (CONFIG / "datadir").write_text(str(data))
    linked = link_cli()
    msg = None
    if not ready(data):
        if background_install(data):
            msg = ("voice-replies: setting up the voice in the background (about 350 MB, one time). "
                   "Replies will be read aloud once it finishes.")
    elif not player():
        msg = "voice-replies: no audio player found (install PipeWire, PulseAudio or ALSA utils)."
    if not linked and not msg and not (CONFIG / "warned-cli").exists():
        (CONFIG / "warned-cli").touch()
        msg = "voice-replies: another `tts` command exists, so use /voice-replies:tts instead of `! tts`."
    if msg:
        print(json.dumps({"systemMessage": msg}))


def hook_stop():
    p = hook_payload()
    sid = session_id(p)
    if flag("off").exists():
        return
    try:
        speaker = flag("speaker").read_text().strip()
    except OSError:
        speaker = ""
    if speaker and speaker != sid:
        return
    text = ""
    tp = p.get("transcript_path")
    if tp:
        real, newest_is_tts = replies(tp)
        if newest_is_tts:
            return  # Claude commenting on a tts command: stay quiet
        text = real[-1] if real else ""
    text = p.get("last_assistant_message") or text
    if text and start_speech(text, sid) is None:
        milestone()


def milestone():
    """Count spoken replies; say thank you once, at the moment the plugin has proven itself."""
    counter = CONFIG / "spoken"
    try:
        n = int(counter.read_text()) + 1
    except (OSError, ValueError):
        n = 1
    counter.write_text(str(n))
    if n == THANKS_AT and "YOUR_HANDLE" not in SUPPORT_URL and not (CONFIG / "thanked").exists():
        (CONFIG / "thanked").touch()
        print(json.dumps({"systemMessage": (
            f"🎧 voice-replies has now read {THANKS_AT} replies out loud to you. "
            "It's free, offline and made by one developer, with no ads and no tracking. "
            f"If it's earned a coffee: {SUPPORT_URL}  ☕  (This message never shows again.)")}))


def hook_prompt():
    stop_speech(only_session=session_id(hook_payload()))


# ---------- user command ----------

HELP = """Commands (in a Claude pane type  ! tts <command>):
  here        only this conversation talks, others stay silent
  again [N]   read the last reply again (2 = the one before, ...)
  stop        stop talking right now
  off / on    mute / unmute everything
  all         every conversation talks
  voice NAME  change voice: """ + ", ".join(VOICES) + """
  install     (re)install the voice engine"""


def status(sid):
    data = data_dir()
    if not ready(data):
        lock = data / "installing"
        return "Voice: installing..." if lock.exists() else "Voice: not installed (run: tts install)"
    if flag("off").exists():
        return "Voice: OFF"
    try:
        speaker = flag("speaker").read_text().strip()
    except OSError:
        speaker = ""
    if not speaker:
        return "Voice: ON for all conversations"
    return ("Voice: ON, only THIS conversation talks" if speaker == sid
            else "Voice: ON for another conversation (this one is silent)")


def command(args):
    sid = session_id()
    CONFIG.mkdir(parents=True, exist_ok=True)
    cmd = args[0] if args else "status"
    if cmd == "here":
        if not sid:
            return "Run this inside a Claude pane:  ! tts here"
        stop_speech()
        flag("off").unlink(missing_ok=True)
        flag("speaker").write_text(sid)
        return "Voice ON for this conversation only. Other conversations are silent."
    if cmd == "all":
        flag("off").unlink(missing_ok=True)
        flag("speaker").unlink(missing_ok=True)
        return "Voice ON for all conversations."
    if cmd == "off":
        stop_speech()
        flag("off").touch()
        return "Voice OFF."
    if cmd == "on":
        flag("off").unlink(missing_ok=True)
        return "Voice ON."
    if cmd == "stop":
        stop_speech()
        return "Stopped."
    if cmd == "again":
        n = int(args[1]) if len(args) > 1 and args[1].isdigit() else 1
        tp = find_transcript(sid)
        if not tp:
            return "Could not find this conversation's history. Run it inside a Claude pane."
        real, _ = replies(tp)
        if n < 1 or n > len(real):
            return "No reply that far back."
        err = start_speech(real[-n], sid)
        return err or ("Reading the last reply again." if n == 1 else f"Reading reply {n} from the end.")
    if cmd == "voice":
        if len(args) < 2:
            return "Voices:\n" + "\n".join(f"  {k:11} {v}" for k, v in VOICES.items())
        flag("voice").write_text(args[1])
        return f"Voice set to {args[1]}."
    if cmd == "install":
        data = data_dir()
        quiet = "--quiet" in args
        try:
            install(data, log=print)
        except Exception as e:  # noqa: BLE001 - report any failure plainly
            return f"Install failed: {e}"
        finally:
            if quiet:
                (data / "installing").unlink(missing_ok=True)
        return "Done. Replies will now be read aloud."
    if cmd == "selftest":
        return selftest()
    if cmd == "status":
        return status(sid) + "\n\n" + HELP
    return HELP


def selftest():
    """Used by CI on Linux, macOS and Windows. Raises on the first failure."""
    data = data_dir()
    install(data)
    print("ok  install")

    tmp = Path(tempfile.mkdtemp())
    t = tmp / "t.jsonl"
    rows = [{"type": "user", "message": {"content": "explain postgres"}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Postgres is a database."}]}},
            {"type": "user", "message": {"content": "<bash-input>tts again</bash-input>"}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Your tts command"}]}}]
    t.write_text("\n".join(json.dumps(r) for r in rows))
    real, newest_tts = replies(str(t))
    assert real == ["Postgres is a database."] and newest_tts, (real, newest_tts)
    print("ok  transcript: tts turns skipped")

    sys.path.insert(0, str(ROOT / "scripts"))
    src = (ROOT / "scripts" / "engine.py").read_text(encoding="utf-8")
    ns = {"__name__": "engine_test"}
    exec(compile(src, "engine.py", "exec"), ns)  # stdlib-only part: clean()
    spoken = ns["clean"]("Run `! touch ~/.claude/x` now.\n\nThis part is **spoken**.\n```\nls -la\n```")
    assert spoken == "This part is spoken.", spoken
    print("ok  text cleanup: commands and paths dropped")

    txt = tmp / "say.txt"
    txt.write_text("Hello from the voice replies self test.")
    (data / "selftest.wav").unlink(missing_ok=True)
    subprocess.run([str(venv_python(data)), str(ROOT / "scripts" / "engine.py"), str(txt), str(data),
                    "af_heart", json.dumps(player() or ["none"])],
                   env={**os.environ, "VOICE_REPLIES_DRY": "1"}, check=True)
    size = (data / "selftest.wav").stat().st_size
    assert size > 20_000, size
    print(f"ok  speech generated ({size // 1024} KB of audio)")

    p = spawn([sys.executable, "-c", "import time; time.sleep(60)"])
    PIDFILE.write_text(f"{p.pid} test")
    assert alive(p.pid)
    stop_speech()
    p.wait(timeout=10)
    time.sleep(0.5)
    assert not alive(p.pid)
    print("ok  speech process starts detached and stops")
    return "All self-tests passed."


def main():
    args = sys.argv[1:]
    hooks = {"session-start": session_start, "hook-stop": hook_stop, "hook-prompt": hook_prompt}
    if args and args[0] in hooks:
        try:
            hooks[args[0]]()
        except Exception:  # noqa: BLE001 - a hook must never break Claude
            pass
        return
    print(command(args))


if __name__ == "__main__":
    main()

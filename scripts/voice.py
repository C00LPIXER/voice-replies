#!/usr/bin/env python3
"""voice-replies: Claude Code reads its replies aloud with a natural offline voice.

Hooks:   voice.py session-start | hook-stop | hook-prompt     (JSON on stdin)
Command: voice.py here | all | off | on | stop | again [N] | voice [NAME] | status | install

Only the Python standard library is used here; the voice engine itself
(Kokoro) lives in its own virtual environment under the plugin data folder.

Stopping speech never kills processes by PID. Each speech run gets a random
token written to CONFIG/speaking; the engine watches that file and exits on its
own as soon as the token there is no longer its own.
"""
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "voice-replies"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir())
CONTROL = CONFIG / "speaking"  # "<token> <session>" while a run may speak, else "stopped"
MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
# SHA-256 of the official release files; a download that doesn't match is rejected.
MODEL_FILES = {
    "kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
LOCKFILE = ROOT / "requirements.txt"  # exact versions + hashes of every Python package
VOICE_NAME = re.compile(r"^[a-z]{2}_[a-z]{2,20}$")
VOICES = {
    "af_heart": "American female (default)", "af_bella": "American female",
    "am_michael": "American male", "am_fenrir": "American male",
    "bf_emma": "British female", "bm_george": "British male",
}
PLAYERS = [["pw-play"], ["paplay"], ["afplay"], ["aplay", "-q"]]
IS_WIN = os.name == "nt"
SUPPORT_URL = "https://buymeacoffee.com/YOUR_HANDLE"  # set before publishing
THANKS_AT = 100  # spoken replies before the one-time thank-you message
INSTALL_STALE_SECONDS = 30 * 60
TAIL_BYTES = 512 * 1024  # the Stop hook only needs the end of the transcript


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


def write_atomic(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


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
    """Installed, and installed from the current lock file and model list."""
    try:
        return (data / "ready").read_text().strip() == install_id()
    except OSError:
        return False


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


# ---------- speech control ----------

def stop_speech(only_session: str = ""):
    """Ask the running engine to stop. It sees the change within ~0.1 s and exits itself."""
    if only_session:
        try:
            owner = (CONTROL.read_text().split() + ["", ""])[1]
        except OSError:
            return
        if owner != only_session:
            return
    write_atomic(CONTROL, "stopped")


def launch(text: str, sid: str, dry: bool = False):
    """Start the engine for `text`. Returns (Popen, None) or (None, error message)."""
    data = data_dir()
    if not ready(data):
        return None, "The voice is still being installed. Try again in a minute."
    play = player()
    if not play and not dry:
        return None, "No audio player found (need pw-play, paplay, aplay or afplay)."
    fd, path = tempfile.mkstemp(prefix="voice-replies-", suffix=".txt", dir=RUNTIME)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    voice = "af_heart"
    try:
        saved = flag("voice").read_text().strip()
        voice = saved if VOICE_NAME.match(saved) else voice
    except OSError:
        pass
    token = secrets.token_hex(8)
    write_atomic(CONTROL, f"{token} {sid or '-'}")  # this also tells any older run to stop
    cmd = [str(venv_python(data)), str(ROOT / "scripts" / "engine.py"),
           path, str(data), voice, json.dumps(play or ["none"]), str(CONTROL), token]
    if dry:
        cmd.append("--dry")
    return spawn(cmd), None


def start_speech(text: str, sid: str):
    return launch(text, sid)[1]


# ---------- reading the transcript ----------

def is_tts_command(content: str) -> bool:
    return bool(re.match(r"<bash-input>\s*tts\b", content)) or bool(
        re.search(r"<command-name>/?(voice-replies:)?tts</command-name>", content))


def read_lines(transcript: str, tail: int = 0):
    with open(transcript, "rb") as f:
        if tail:
            size = f.seek(0, os.SEEK_END)
            if size > tail:
                f.seek(size - tail)
                f.readline()  # drop the partial first line
            else:
                f.seek(0)
        for raw in f:
            yield raw.decode("utf-8", "replace")


def replies(transcript: str, tail: int = 0):
    """Return (list of final answers oldest->newest, newest_turn_is_tts_command)."""
    turns = []  # [skip, parts]
    try:
        lines = list(read_lines(transcript, tail))
    except OSError:
        return [], False
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict):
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
                text = " ".join(str(c.get("text", "")) for c in content if isinstance(c, dict))
                turns.append([is_tts_command(text), []])
        elif e.get("type") == "assistant" and turns and isinstance(content, list):
            for c in content:
                if not isinstance(c, dict):
                    continue
                if c.get("type") == "tool_use":
                    turns[-1][1] = []  # keep only the text after the last tool call
                elif c.get("type") == "text" and str(c.get("text", "")).strip():
                    turns[-1][1].append(str(c["text"]))
    if tail and not turns:
        return replies(transcript)  # the tail held no user turn at all: read everything
    real = ["\n\n".join(p) for skip, p in turns if not skip and p]
    return real, bool(turns) and turns[-1][0]


def find_transcript(sid: str):
    if not sid or not re.fullmatch(r"[0-9A-Za-z-]{8,64}", sid):
        return None
    hits = sorted((Path.home() / ".claude" / "projects").glob(f"*/{sid}.jsonl"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    return str(hits[0]) if hits else None


# ---------- install ----------

def install(data: Path, log=print):
    data.mkdir(parents=True, exist_ok=True)
    # Packages come only from requirements.txt: exact versions, each checked by SHA-256.
    uv = shutil.which("uv") or next((str(p) for p in [
        Path.home() / ".local/bin/uv", Path.home() / ".cargo/bin/uv"] if p.exists()), None)
    if uv:
        log("Preparing the voice engine (uv)...")
        subprocess.run([uv, "venv", "-q", "--allow-existing", "--python", "3.12", str(data / "venv")], check=True)
        subprocess.run([uv, "pip", "install", "-q", "--python", str(venv_python(data)),
                        "--require-hashes", "--only-binary", ":all:", "-r", str(LOCKFILE)], check=True)
    else:
        if not (3, 10) <= sys.version_info[:2] <= (3, 13):
            raise RuntimeError(
                "Python 3.10-3.13 or 'uv' is needed. Install uv "
                "(https://docs.astral.sh/uv/getting-started/installation/), then run:  tts install")
        log("Preparing the voice engine (pip)...")
        if not venv_python(data).exists():
            subprocess.run([sys.executable, "-m", "venv", str(data / "venv")], check=True)
        subprocess.run([str(venv_python(data)), "-m", "pip", "install", "-q",
                        "--require-hashes", "--only-binary", ":all:", "-r", str(LOCKFILE)], check=True)
    for name, expected in MODEL_FILES.items():
        dest = data / name
        if dest.exists() and sha256(dest) == expected:
            continue
        log(f"Downloading {name}...")
        for attempt in range(5):
            fd, part = tempfile.mkstemp(dir=data, prefix=f".{name}.", suffix=".part")
            try:
                with os.fdopen(fd, "wb") as out, \
                        urllib.request.urlopen(MODEL_URL + name, timeout=60) as resp:
                    shutil.copyfileobj(resp, out, 1 << 20)
                if sha256(Path(part)) != expected:
                    raise RuntimeError(f"{name} failed its integrity check (SHA-256 mismatch); not used.")
                os.replace(part, dest)
                break
            except OSError:
                if attempt == 4:
                    raise
                time.sleep(3)
            finally:
                Path(part).unlink(missing_ok=True)
    (data / "ready").write_text(install_id())
    log("Voice installed.")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def install_id() -> str:
    """Changes whenever the locked packages or model change, which triggers a re-install."""
    return hashlib.sha256(LOCKFILE.read_bytes() + json.dumps(MODEL_FILES).encode()).hexdigest()[:16]


def take_install_lock(data: Path) -> bool:
    """Atomically claim the install, so several panes starting at once install only once."""
    lock = data / "installing"
    try:
        if time.time() - lock.stat().st_mtime > INSTALL_STALE_SECONDS:
            lock.unlink(missing_ok=True)  # left behind by a crashed install
    except OSError:
        pass
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        return True
    except FileExistsError:
        return False


def background_install(data: Path):
    """Start install in the background unless one is already running."""
    data.mkdir(parents=True, exist_ok=True)
    if not take_install_lock(data):
        return False
    with open(data / "install.log", "w") as log:
        spawn([sys.executable, __file__, "install", "--quiet"], stdout=log, stderr=subprocess.STDOUT,
              env={**os.environ, "CLAUDE_PLUGIN_DATA": str(data)})
    return True


def is_our_link(link: Path) -> bool:
    try:
        t = os.readlink(link).replace("\\", "/")
    except OSError:
        return False
    return t.endswith("/bin/tts") and "voice-replies" in t


def link_cli():
    """Put a `tts` command on PATH so `! tts here` works in any pane.

    Never replaces another program: only creates the link, refreshes our own
    link (its path changes on plugin updates), or replaces a dangling link.
    """
    if IS_WIN:
        return True  # symlinks need admin rights on Windows; /voice-replies:tts covers it
    link = Path.home() / ".local" / "bin" / "tts"
    target = ROOT / "bin" / "tts"
    try:
        link.parent.mkdir(parents=True, exist_ok=True)
        if link.is_symlink():
            if Path(os.readlink(link)) == target:
                return True
            if link.exists() and not is_our_link(link):
                return False  # someone else's tts
            link.unlink()
        elif link.exists():
            return False  # a real file named tts: leave it alone
        link.symlink_to(target)
        return True
    except OSError:
        return False


# ---------- hooks ----------

def hook_payload():
    try:
        p = json.load(sys.stdin)
        return p if isinstance(p, dict) else {}
    except ValueError:
        return {}


def session_start():
    hook_payload()
    data = data_dir()
    CONFIG.mkdir(parents=True, exist_ok=True)
    write_atomic(CONFIG / "datadir", str(data))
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
    if isinstance(tp, str) and tp:
        real, newest_is_tts = replies(tp, tail=TAIL_BYTES)
        if newest_is_tts:
            return  # Claude commenting on a tts command: stay quiet
        text = real[-1] if real else ""
    last = p.get("last_assistant_message")
    text = last if isinstance(last, str) and last else text
    if text and start_speech(text, sid) is None:
        milestone()


def milestone():
    """Count spoken replies; say thank you once, at the moment the plugin has proven itself."""
    counter = CONFIG / "spoken"
    try:
        n = int(counter.read_text()) + 1
    except (OSError, ValueError):
        n = 1
    write_atomic(counter, str(n))
    if n == THANKS_AT and "YOUR_HANDLE" not in SUPPORT_URL and not (CONFIG / "thanked").exists():
        (CONFIG / "thanked").touch()
        print(json.dumps({"systemMessage": (
            f"🎧 voice-replies has now read {THANKS_AT} replies out loud to you. "
            "It's free, offline and made by one developer, with no ads and no tracking. "
            f"If it's earned a coffee: {SUPPORT_URL}  ☕  (This message never shows again.)")}))


def hook_prompt():
    sid = session_id(hook_payload())
    if sid:  # without a session id we can't tell whose speech it is, so leave it
        stop_speech(only_session=sid)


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
        write_atomic(flag("speaker"), sid)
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
        if not VOICE_NAME.match(args[1]):
            return "That isn't a voice name. Run  tts voice  to see the list."
        write_atomic(flag("voice"), args[1])
        return f"Voice set to {args[1]}."
    if cmd == "install":
        data = data_dir()
        quiet = "--quiet" in args  # started by background_install, which holds the lock
        if not quiet and not take_install_lock(data):
            return "An install is already running. Try again in a few minutes."
        try:
            install(data, log=print)
        except Exception as e:  # noqa: BLE001 - report any failure plainly
            return f"Install failed: {e}"
        finally:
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

    for name, expected in MODEL_FILES.items():
        assert sha256(data / name) == expected, name
    assert ready(data)
    print("ok  model files match their SHA-256 fingerprints")

    tmp = Path(tempfile.mkdtemp())
    t = tmp / "t.jsonl"
    rows = [{"type": "user", "message": {"content": "explain postgres"}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Postgres is a database."}]}},
            {"type": "user", "message": {"content": "<bash-input>tts again</bash-input>"}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Your tts command"}]}}]
    t.write_text("\n".join(json.dumps(r) for r in rows))
    real, newest_tts = replies(str(t))
    assert real == ["Postgres is a database."] and newest_tts, (real, newest_tts)
    assert replies(str(t), tail=150)[1], "tail read must still see the newest turn"
    print("ok  transcript: tts turns skipped, tail read works")

    src = (ROOT / "scripts" / "engine.py").read_text(encoding="utf-8")
    ns = {"__name__": "engine_test"}
    exec(compile(src, "engine.py", "exec"), ns)  # stdlib-only part: clean()
    spoken = ns["clean"]("Run `! touch ~/.claude/x` now.\n\nThis part is **spoken**.\n```\nls -la\n```")
    assert spoken == "This part is spoken.", spoken
    print("ok  text cleanup: commands and paths dropped")

    (data / "selftest.wav").unlink(missing_ok=True)
    p, err = launch("Hello from the voice replies self test.", "selftest", dry=True)
    assert p, err
    assert p.wait(timeout=120) == 0
    size = (data / "selftest.wav").stat().st_size
    assert size > 20_000, size
    print(f"ok  speech generated ({size // 1024} KB of audio)")

    long_text = " ".join(f"This is test sentence number {i}." for i in range(80))
    p, err = launch(long_text, "selftest", dry=True)
    assert p, err
    time.sleep(2)
    t0 = time.time()
    stop_speech()
    p.wait(timeout=15)
    print(f"ok  stop works without killing anything ({time.time() - t0:.1f} s)")

    assert command(["voice", "../../etc/passwd"]).startswith("That isn't")
    out = subprocess.run([sys.executable, __file__, "from-skill", "x", "voice;", "rm", "-rf"],
                         capture_output=True, text=True).stdout
    assert out.startswith("Only these work"), out
    print("ok  bad input rejected")

    assert take_install_lock(tmp) and not take_install_lock(tmp)
    print("ok  only one install can run at a time")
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
    if args[:1] == ["from-skill"]:
        # The /voice-replies:tts slash command passes its arguments as one string.
        # Accept only plain words and numbers.
        if len(args) > 1 and re.fullmatch(r"[0-9a-f-]{36}", args[1]):
            os.environ["CLAUDE_CODE_SESSION_ID"] = args[1]  # this conversation's id
        raw = " ".join(args[2:]).strip()
        if not re.fullmatch(r"[A-Za-z0-9_ ]{0,40}", raw):
            print("Only these work: here, again [N], stop, off, on, all, voice [NAME], install")
            return
        args = raw.split()
    print(command(args))


if __name__ == "__main__":
    main()

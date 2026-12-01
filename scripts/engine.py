"""Speak text with Kokoro. Runs inside the plugin's own virtual environment.

engine.py TEXT_FILE DATA_DIR VOICE PLAYER_JSON CONTROL_FILE TOKEN [--dry]   (TEXT_FILE is deleted after reading)
Stops by itself as soon as CONTROL_FILE no longer starts with TOKEN.
"""
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

MAX_CHARS = 1500  # long replies: read the beginning only

TECHY = re.compile(
    r"https?://|(^|[\s(])(~|\.{1,2})?/[\w.~-]+/|\b[\w-]+\.(sh|py|json|md|js|ts|txt|yml|yaml|toml|wav|onnx)\b"
    r"|[{}<>=$]|&&|\|\||--\w|\b(sudo|dnf|apt|brew|pip|npm|jq|curl|grep|sed|chmod|cd|ls)\s"
)


# Anything that looks like a credential: never say it out loud (screen-share, open office, recordings).
SECRET = re.compile(
    r"\b(sk|pk|rk|ghp|gho|ghs|github_pat|xox[abprs]|AKIA|AIza|glpat|hf|eyJ)[-_A-Za-z0-9]{8,}"
    r"|\b[A-Fa-f0-9]{32,}\b|\b[A-Za-z0-9+/_-]{32,}={0,2}"
    r"|(?i:\b(password|passwd|secret|api[_ ]?key|token)\b\s*[:=]\s*\S+)"
)


def clean(t: str) -> str:
    """Keep plain sentences; drop code, commands, paths, links and symbols."""
    t = re.sub(r"```.*?```", "\n", t, flags=re.S)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)

    def inline(m):  # keep simple words like `voice`; mark commands/paths
        w = m.group(1).lstrip("/")
        return w if re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]{0,24}", w) else "\x00"
    t = re.sub(r"`([^`]*)`", inline, t)

    keep = []
    for line in t.splitlines():
        s = line.strip()
        if not s or s.startswith("|") or re.match(r"^[!$]\s", s):
            continue
        s = re.sub(r"^([-*+]|\d+[.)])\s+", "", s)
        for sent in re.split(r"(?<=[.!?])\s+", s):
            if "\x00" in sent or TECHY.search(sent) or SECRET.search(sent):
                continue
            sent = re.sub(r"[*_#>|`→←✓✗•]+", " ", sent).strip()
            sent = re.sub(r"\s+([.,!?:;])", r"\1", sent)
            if re.search(r"[A-Za-z]{2}", sent):
                if not re.search(r"[.!?:]$", sent):
                    sent += "."
                keep.append(sent)
    t = re.sub(r"\s+", " ", " ".join(keep)).strip()
    t = re.sub(r":$", ".", t)
    if len(t) > MAX_CHARS:
        t = t[:MAX_CHARS].rsplit(".", 1)[0] + "."
    return t


def chunks(t: str):
    buf = ""
    for p in re.split(r"(?<=[.!?])\s+", t):
        buf = f"{buf} {p}".strip()
        if len(buf) > 120:
            yield buf
            buf = ""
    if buf:
        yield buf


def main():
    text_file, data, voice = sys.argv[1], sys.argv[2], sys.argv[3]
    player, control, token = json.loads(sys.argv[4]), sys.argv[5], sys.argv[6]
    dry = "--dry" in sys.argv[7:]  # self-test: keep the audio, don't play it
    try:
        with open(text_file, encoding="utf-8") as f:
            text = clean(f.read())
    finally:
        os.unlink(text_file)
    if len(text) < 2:
        return

    stop = threading.Event()
    current = {"proc": None}
    wavs = []  # every temp file we create, removed on exit

    def still_mine() -> bool:
        try:
            with open(control, encoding="utf-8") as f:
                return f.read().split(" ")[0] == token
        except OSError:
            return False

    def watch():  # stop ourselves when someone else takes over or asks us to stop
        while not stop.is_set():
            if not still_mine():
                stop.set()
                p = current["proc"]
                if p and p.poll() is None:
                    p.terminate()
                if player == ["winsound"]:
                    import winsound
                    winsound.PlaySound(None, 0)
                return
            time.sleep(0.1)

    threading.Thread(target=watch, daemon=True).start()

    import soundfile as sf
    from kokoro_onnx import Kokoro
    k = Kokoro(os.path.join(data, "kokoro-v1.0.onnx"), os.path.join(data, "voices-v1.0.bin"))
    if voice not in k.get_voices():
        voice = "af_heart"

    q: queue.Queue = queue.Queue(maxsize=3)

    def play_file(wav):
        if dry:
            shutil.copyfile(wav, os.path.join(data, "selftest.wav"))
        elif player == ["winsound"]:
            import winsound
            winsound.PlaySound(wav, winsound.SND_FILENAME | winsound.SND_ASYNC)
            stop.wait(sf.info(wav).duration + 0.1)
        else:
            current["proc"] = subprocess.Popen(player + [wav], stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL)
            current["proc"].wait()

    def play():
        while not stop.is_set():
            try:
                wav = q.get(timeout=0.2)
            except queue.Empty:
                continue
            if wav is None:
                return
            play_file(wav)

    th = threading.Thread(target=play, daemon=True)
    th.start()
    lang = "en-gb" if voice.startswith("b") else "en-us"
    try:
        for s in chunks(text):
            if stop.is_set():
                break
            samples, rate = k.create(s, voice=voice, speed=1.05, lang=lang)
            fd, wav = tempfile.mkstemp(suffix=".wav", prefix="voice-replies-")
            os.close(fd)
            wavs.append(wav)
            sf.write(wav, samples, rate)
            while not stop.is_set():
                try:
                    q.put(wav, timeout=0.2)
                    break
                except queue.Full:
                    continue
    finally:
        while th.is_alive() and not stop.is_set():
            try:
                q.put(None, timeout=0.2)
                break
            except queue.Full:
                continue
        th.join(timeout=600)
        stop.set()
        for w in wavs:
            try:
                os.unlink(w)
            except OSError:
                pass


if __name__ == "__main__":
    main()

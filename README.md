# voice-replies

[![test](https://github.com/C00LPIXER/voice-replies/actions/workflows/test.yml/badge.svg)](https://github.com/C00LPIXER/voice-replies/actions/workflows/test.yml)

Claude Code reads its replies **aloud in a natural, human-sounding voice**. Pair it with Claude Code's built-in `/voice` dictation (hold Space to talk) and you can talk to Claude and hear its answers.

- **Natural voice, fully offline.** Uses [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), which runs on your own CPU. Nothing is sent to any server.
- **Only the words that matter.** Code blocks, tables, shell commands, file paths, links and symbols are skipped. You hear the explanation, not `exclamation dash slash`.
- **Never says your secrets.** Anything that looks like an API key, token or password is left out, so it's safe while screen-sharing or recording.
- **Several conversations at once?** Choose the one that talks; the others stay silent.
- **Stop instantly, or replay** the last reply (or any earlier one).
- **Zero setup.** On first start it installs itself in the background.

## Why voice-replies?

Built around what people complain about in other voice tools for coding agents:

| Common complaint | voice-replies |
|---|---|
| "Setup is painful / broke my Python" | Installs itself in the background, in its own private environment, with locked versions |
| "Doesn't work on Windows" | Windows, macOS and Linux, tested on all three in CI |
| "Several sessions talk over each other" | Only the newest reply speaks, and `/tts here` picks the one conversation that talks |
| "It reads code and tables out loud" | Only plain sentences are spoken |
| "It sounded like a robot" | Kokoro, a natural neural voice |
| "Cloud TTS costs money / sends my code away" | Free and fully offline, nothing leaves your computer |
| "Can't stop it or hear it again" | `/tts stop`, plus `/tts again 2` to replay an earlier reply |

## Install

In Claude Code:

```
/plugin marketplace add C00LPIXER/voice-replies
/plugin install voice-replies@voice-replies
```

Restart Claude Code. On first start you'll see *"setting up the voice in the background"*. It downloads the voice model once (about 350 MB), then every reply is read aloud.

To talk instead of type, run `/voice` once and **hold Space** while speaking. Control the voice with `/tts` (see below).

## Commands

Type `/tts` in Claude Code. It appears in the `/` menu, so there's nothing to memorise.

| Command | What it does |
|---|---|
| `/tts here` | Only **this** conversation talks; all others are silent |
| `/tts again` | Read the last reply again |
| `/tts again 2` | Read the reply before that (3, 4, ... go further back) |
| `/tts stop` | Stop talking right now |
| `/tts off` / `/tts on` | Mute / unmute everything |
| `/tts all` | Every conversation talks |
| `/tts voice` | List voices; `/tts voice am_michael` to switch |
| `/tts` | Show the current state |

`/tts -again` and `/tts --again` work too, if that's your habit.

**Terminal shortcut:** `! tts stop` (or any command above) runs instantly without going through Claude.

Sending a new message stops that conversation's speech automatically.

## Voices

`af_heart` (default, American female), `af_bella`, `am_michael`, `am_fenrir` (American male), `bf_emma` (British female), `bm_george` (British male).

## Requirements

Works on **Windows, macOS and Linux**, wherever Claude Code runs on your own computer:

| Where | Works? | Notes |
|---|---|---|
| Terminal (`claude`) | ✅ | Everything, including the `! tts` shortcut |
| Claude desktop app, Code tab | ✅ | Install with **+ → Add plugins**. Use `/tts` |
| VS Code extension | ✅ | Install with `/plugins`. Use `/tts` (VS Code has no `!` shortcut) |
| JetBrains IDEs | ✅ | Runs Claude Code in the IDE terminal, same as the terminal |
| Cloud sessions (claude.ai/code) | ❌ | Claude runs on a remote server there, so there are no speakers to play on |
| WSL sessions in the desktop app | ❌ | The desktop app doesn't load plugins in WSL sessions |

- **Windows:** [Git for Windows](https://git-scm.com/downloads/win), which Claude Code recommends anyway. Claude Code runs plugin hooks with its Git Bash.
- **Python 3** ([python.org](https://www.python.org/downloads/); already there on macOS and most Linux). For the voice engine's private environment it uses [uv](https://docs.astral.sh/uv/) if you have it, otherwise Python 3.10 to 3.13. Your system Python is never changed.
- **Audio:** nothing to install on Windows or macOS. On Linux, any of PipeWire, PulseAudio or ALSA.
- About 400 MB of disk space.

| | Windows | macOS | Linux |
|---|---|---|---|
| Plays audio with | built-in Windows sound | `afplay` (built in) | `pw-play`, `paplay` or `aplay` |

## Privacy and security

- **Offline after setup.** No telemetry, no analytics, no account. Your conversations never leave your computer, and it only goes online to install (first start, or an update that changes the voice engine).
- **Verified downloads.** The voice model is checked against SHA-256 fingerprints, and every Python package is installed from a hash-locked file.
- **Nothing system-wide.** The voice engine lives in its own private environment, and your system Python is never touched.

Full details, and how to report a problem privately, are in [SECURITY.md](SECURITY.md).

## Where things live

| What | Where |
|---|---|
| Voice engine and model | Claude Code's plugin data folder (removed when you uninstall the plugin) |
| Settings (mute, voice, which conversation talks) | `~/.config/voice-replies/` |

## Uninstall

```
/plugin uninstall voice-replies@voice-replies
rm -rf ~/.config/voice-replies
```

## ☕ Did Claude just talk you through a bug?

**voice-replies** is free, open source and fully offline. No ads, no tracking, no paid tier, no account. It's built by one developer in the evenings.

If it has saved your eyes from even one wall of terminal text, a coffee keeps it going:

<a href="https://buymeacoffee.com/amalkrishnap"><img src="https://img.shields.io/badge/Buy_me_a_coffee-☕-FFDD00?style=for-the-badge&labelColor=1a1a1a" alt="Buy me a coffee" height="42"></a>

Every coffee goes straight into what you'll hear next: **more voices · a speed control · faster start-up.**

Not in a coffee mood? A ⭐ on this repo helps other developers find it, and that means a lot too.

## Licence

MIT. The Kokoro model is Apache-2.0; [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) is MIT.

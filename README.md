# voice-replies

[![test](https://github.com/C00LPIXER/voice-replies/actions/workflows/test.yml/badge.svg)](https://github.com/C00LPIXER/voice-replies/actions/workflows/test.yml)

Claude Code reads its replies **aloud in a natural, human-sounding voice**. Pair it with Claude Code's built-in `/voice` dictation (hold Space to talk) and you can talk to Claude and hear its answers.

- **Natural voice, fully offline.** Uses [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), which runs on your own CPU. Nothing is sent to any server.
- **Only the words that matter.** Code blocks, shell commands, file paths, links and symbols are skipped. You hear the explanation, not `exclamation dash slash`.
- **Several conversations at once?** Choose the one that talks; the others stay silent.
- **Stop instantly, or replay** the last reply (or any earlier one).
- **Zero setup.** On first start it installs itself in the background.

## Install

In Claude Code:

```
/plugin marketplace add C00LPIXER/voice-replies
/plugin install voice-replies@voice-replies
```

Restart Claude Code. On first start you'll see *"setting up the voice in the background"*. It downloads the voice model once (about 350 MB), then every reply is read aloud.

To talk instead of type, run `/voice` once and **hold Space** while speaking.

## Commands

Type these in the Claude prompt. The `!` runs them instantly without asking Claude:

| Command | What it does |
|---|---|
| `! tts here` | Only **this** conversation talks; all others are silent |
| `! tts again` | Read the last reply again |
| `! tts again 2` | Read the reply before that (3, 4, ... go further back) |
| `! tts stop` | Stop talking right now |
| `! tts off` / `! tts on` | Mute / unmute everything |
| `! tts all` | Every conversation talks |
| `! tts voice` | List voices; `! tts voice am_michael` to switch |
| `! tts` | Show the current state |

The same commands also work as a slash command: `/voice-replies:tts here`.

Sending a new message stops the speech of that conversation automatically.

## Voices

`af_heart` (default, American female), `af_bella`, `am_michael`, `am_fenrir` (American male), `bf_emma` (British female), `bm_george` (British male).

## Requirements

Works on **Windows, macOS and Linux**, anywhere Claude Code runs on your own computer: the terminal, the Claude desktop app and the VS Code / JetBrains extensions. (Not in cloud sessions on claude.ai/code: the sound would play on the remote server.)

- **[uv](https://docs.astral.sh/uv/getting-started/installation/)** (recommended) or Python 3.10 to 3.13. The plugin uses it to build a private environment for the voice engine and never touches your system Python. If neither is found, the plugin tells you.
- **Audio:** nothing to install on Windows or macOS. On Linux, any of PipeWire, PulseAudio or ALSA.
- About 400 MB of disk space.

| | Windows | macOS | Linux |
|---|---|---|---|
| Plays audio with | built-in Windows sound | `afplay` (built in) | `pw-play`, `paplay` or `aplay` |
| Control commands | `/voice-replies:tts here` | `! tts here` | `! tts here` |

On Windows, use the slash command form (`/voice-replies:tts again`, `/voice-replies:tts stop`, ...).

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
| `tts` command | `~/.local/bin/tts` on macOS and Linux (a link; never replaces another program's `tts`) |

## Uninstall

```
/plugin uninstall voice-replies@voice-replies
rm -rf ~/.config/voice-replies ~/.local/bin/tts
```

## ☕ Did Claude just talk you through a bug?

**voice-replies** is free, open source and fully offline. No ads, no tracking, no paid tier, no account. It's built by one developer in the evenings.

If it has saved your eyes from even one wall of terminal text, a coffee keeps it going:

<a href="https://buymeacoffee.com/YOUR_HANDLE"><img src="https://img.shields.io/badge/Buy_me_a_coffee-☕-FFDD00?style=for-the-badge&labelColor=1a1a1a" alt="Buy me a coffee" height="42"></a>

Every coffee goes straight into what you'll hear next: **more voices · a speed control · faster start-up.**

Not in a coffee mood? A ⭐ on this repo helps other developers find it, and that means a lot too.

## Licence

MIT. The Kokoro model is Apache-2.0; [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) is MIT.

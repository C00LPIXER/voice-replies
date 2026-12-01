# Security policy

## Reporting a vulnerability

Please **don't open a public issue** for security problems. Use GitHub's private reporting instead: **Security → Report a vulnerability** on this repository. You'll get a reply within 7 days, and a fix or a plan within 30 days.

## Supported versions

Only the latest release gets security fixes.

## What this plugin does on your computer

Being clear about this is part of keeping you safe:

| Action | When | Details |
|---|---|---|
| Reads Claude Code conversation files | After each reply, and on `tts again` | Only to find the reply to read aloud. Nothing is stored or sent anywhere. |
| Downloads the voice model | Once, on first start | From the official [kokoro-onnx release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) on GitHub, over HTTPS. Each file is checked against a SHA-256 fingerprint in `scripts/voice.py`; a mismatch is rejected. |
| Installs Python packages | Once, on first start, and again only if a plugin update changes them | Only from `requirements.txt`: exact versions, each verified by SHA-256 (`--require-hashes`), pre-built wheels only (`--only-binary :all:`, so no package build scripts run). They go into a private environment inside Claude Code's plugin data folder. Your system Python is never changed. If you use `uv`, it may also download its own verified Python 3.12 build. |
| Writes small settings files | When you use `/tts` | `~/.config/voice-replies/` (mute, chosen voice, which conversation talks). |
| Plays audio | After each reply | With the system's own player. |

It has **no telemetry, no analytics and no account**. Outside of installing (first start, or a plugin update that changes the packages) it makes **no network connections at all**. During install it contacts only `github.com` (and its download hosts `objects.githubusercontent.com`, `release-assets.githubusercontent.com`) for the voice model, and `pypi.org` / `files.pythonhosted.org` for Python packages.

## Design choices that limit risk

- Hooks never use `shell=True`. Every program is started with a fixed argument list, and reply text is passed through a private temporary file, never on a command line.
- The `/tts` slash command can't be started by Claude itself (`disable-model-invocation`), so text in a web page or file can't trigger it. Its permission rule allows only this plugin's own script, and the script accepts only plain words and numbers. If someone types extra shell syntax into the command themselves, Claude Code's permission check asks before running the extra part (tested).
- Sentences that contain anything resembling an API key, token or password are never spoken aloud.
- Voice names are checked against a strict pattern before use.
- Stopping speech never kills a process by its ID. Each run gets a random token; the voice engine watches a small file in `~/.config/voice-replies/` and exits by itself when its token is replaced. Process-ID reuse can't make it touch another program.
- Several Claude panes can start at the same time: an atomic lock lets only one install run, and only the newest reply speaks.
- Nothing is written outside Claude Code's plugin data folder and `~/.config/voice-replies/` (no PATH changes, no system files).
- CI runs with read-only permissions, and every GitHub Action is pinned to an exact commit.

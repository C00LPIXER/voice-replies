# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-01

### Added
- Claude Code reads every reply aloud with Kokoro, a natural offline voice.
- Code blocks, commands, file paths, links and symbols are skipped; only plain sentences are spoken.
- `tts here`: only one conversation talks when several are open.
- `tts again [N]`: replay the last reply, or one further back.
- `tts stop`, `off`, `on`, `all`, `voice NAME`, and the `/voice-replies:tts` slash command.
- Automatic background setup on first start, on Windows, macOS and Linux.
- One-time thank-you message after 100 spoken replies.

### Security
- Voice model files verified by SHA-256; Python packages installed only from a hash-locked `requirements.txt`, as pre-built wheels.
- Network hosts declared in the plugin manifest; no telemetry.
- Stopping speech never kills processes by ID; one install at a time across panes.
- CI with read-only permissions, actions pinned to commits, Dependabot for actions and pip.

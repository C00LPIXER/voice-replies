---
name: tts
description: Voice replies - choose which conversation talks, stop, replay a reply, change the voice
argument-hint: here | again [N] | stop | off | on | all | voice [NAME] | install
disable-model-invocation: true
allowed-tools: Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" from-skill:*)
---

!`bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" from-skill "${CLAUDE_SESSION_ID}" '$ARGUMENTS'`

Repeat the output above to the user exactly as it is, with no extra words. Do not run any other command.

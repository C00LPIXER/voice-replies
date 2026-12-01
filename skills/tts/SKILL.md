---
name: tts
description: Control spoken replies - which conversation talks, stop, replay the last reply, change voice
argument-hint: here | again [N] | stop | off | on | all | voice [NAME] | install
disable-model-invocation: true
allowed-tools: Bash(bash "${CLAUDE_PLUGIN_ROOT}/bin/tts" from-skill:*)
---

Result of the voice command:

!`bash "${CLAUDE_PLUGIN_ROOT}/bin/tts" from-skill "${CLAUDE_SESSION_ID}" '$ARGUMENTS'`

Show the result above to the user in one short line. Do not run any other command.

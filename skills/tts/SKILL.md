---
name: tts
description: Control spoken replies - which conversation talks, stop, replay the last reply, change voice
argument-hint: here | again [N] | stop | off | on | all | voice [NAME] | install
disable-model-invocation: true
allowed-tools: Bash(bash:*)
---

Result of the voice command:

!`CLAUDE_CODE_SESSION_ID="${CLAUDE_SESSION_ID}" bash "${CLAUDE_PLUGIN_ROOT}/bin/tts" $ARGUMENTS`

Show the result above to the user in one short line. Do not add anything else.

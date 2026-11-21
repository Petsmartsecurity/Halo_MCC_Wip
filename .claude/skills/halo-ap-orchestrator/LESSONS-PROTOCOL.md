# Lessons protocol (all experts)

Every expert owns `LESSONS.md` next to its SKILL.md. Append (never rewrite history) when:
- something you believed turned out wrong, a hook/offset/pattern broke, a test caught a bug, a run crashed,
  or the user reported a problem.

Entry format:
```
## YYYY-MM-DD — <short title>
- Symptom: what was observed (exact error / behaviour)
- Root cause: what was actually wrong (or "unknown — open")
- Fix: what changed (file:line, commit)
- Rule: the one-line rule that would have prevented it
```
Then: if the Rule applies to more than one expert, the orchestrator copies it to
`docs/LESSONS-shared.md` and links it from each affected expert's LESSONS.md.
Fold repeated Rules into the SKILL.md body itself (that is how the skill gets better over time).
Unverified knowledge in SKILL.md is tagged `(unverified)`; remove the tag only with evidence (file, test, log).

## Shared editing rules (2026-11-21)
1. On this machine Python's default encoding is cp1252 and `write_text` writes CRLF. Edit scripts must use
   `read_text(encoding='utf-8')` / `write_bytes(s.encode('utf-8'))`. It broke build_catalog.py once.
2. Backslashes do not survive a bash heredoc that feeds a Python string literal in this shell: a backslash-t
   became a TAB, a backslash-a became a BELL, a backslash-x90 became U+0090. It happened 6 times on 2026-11-21, twice by the orchestrator after writing this rule
   (sigscan test, run-gates.ps1, this file). **Any edit to a line that contains a backslash (Windows paths,
   byte escapes, regexes) goes through the Edit or Write tool, never a heredoc script.**

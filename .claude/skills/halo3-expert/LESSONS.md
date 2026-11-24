# halo3-expert lessons

## 2026-11-24 - Python heredoc with a backslash string killed three scripts
- Symptom: `SyntaxError: unterminated string literal` / silent no-op replace when a heredoc python snippet contained a lone backslash string literal (path separators); one `str.replace` silently did nothing.
- Root cause: backslashes do not survive the bash heredoc into Python literals (already in LESSONS-PROTOCOL shared rule 2).
- Fix: scripts with backslashes go in files via Write, edits via Edit; used `chr(92)` where needed.
- Rule: any snippet containing a backslash is written to a file first (shared rule 2); check a replace actually changed the file (grep after).

## 2026-11-24 - Assuming H2 shapes for H3 hostility
- Symptom: first enum_actors treated team covenant as hostile everywhere; the Arbiter squad and the elites were "hostile".
- Root cause: H3 allegiances are set per mission by `ai_allegiance` in the `mission_*` startup script (covenant is the ALLY team in 010/020/040/050/110).
- Fix: `enum_actors.py` reads the init script (`build_missions.Scenario.allegiances`).
- Rule: for Halo 3-engine games derive team relations from the scenario scripts per mission, never from a global table.

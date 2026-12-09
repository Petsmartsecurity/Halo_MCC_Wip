# Guide: run your own local playtest (seed, server, launcher, cleanup)

How to make a seed from a slot file, host it on your own PC, play it, and shut everything down cleanly. Everything
here is local: nothing leaves your machine, and the slot names are throwaway names used only on your own server.
All commands are PowerShell. `$H` below is the repo folder; set it once per window:

```powershell
$H = "C:\Users\jwmew\Claude Root\halo-ap"
```

## 1. Pick or write a slot file
A slot file (YAML) describes one player: which games, which final mission, which checks. Each playtest keeps its own
folder of slot files under `playtest\players-<name>\` (for example `players-h3-kills\h3kills.yaml`).

To make a new one, copy an existing folder and edit the copy:

```powershell
Copy-Item "$H\playtest\players-h3-kills" "$H\playtest\players-mytest" -Recurse
```

Then open the `.yaml` in the new folder and change:
- `name:` the slot name you will type in the launcher (any short name, e.g. `MyTest`).
- the game switches (`ce_enabled`, `h3_enabled`, `reach_enabled`, ...) and their `*_final_mission`.
- the checks you want (`kill_milestone_interval`, skull options, `effect_items`, `death_link`, ...).

Every option, with its allowed values, is in `dist\HaloAP-release\HaloMCC-template.yaml`. A value outside its range
stops generation with `Error generating option <name>` (example: `kill_milestone_max_percent` only goes 10-80).
`start_inventory:` gives items from the start; giving every Access item except the final's unlocks all missions at once.
One folder = one seed; put several `.yaml` files in it for a multi-slot seed.

## 2. Generate the seed
Halo 2, Halo 3, ODST and Reach are still marked experimental, so the generator refuses them unless
`HALOAP_EXPERIMENTAL=1` is set. `SKIP_REQUIREMENTS_UPDATE=1` stops Archipelago from asking to install packages
(that prompt waits forever).

```powershell
$env:SKIP_REQUIREMENTS_UPDATE='1'; $env:HALOAP_EXPERIMENTAL='1'; Push-Location "$H\.toolchain\ap-run"; ..\ap-venv\Scripts\python.exe Generate.py --player_files_path "$H\playtest\players-mytest" --outputpath "$H\playtest\seed-mytest"; Pop-Location
```

It ends with `Creating final archive at ...\seed-mytest\AP_<number>.zip` and `Done.` That zip is the seed.
Generate again and you get a new zip next to the old one; the server command below always takes the newest.
The generator uses the apworld straight from the repo (`.toolchain\ap-run\worlds\halo_mcc` is a link to
`mcc-ap\apworld\halo_mcc`), so it always matches the code you have checked out.

## 3. Start the server
Open a new PowerShell window for it (it keeps running there) and paste:

```powershell
$H = "C:\Users\jwmew\Claude Root\halo-ap"; $env:SKIP_REQUIREMENTS_UPDATE='1'; cd "$H\.toolchain\ap-run"; ..\ap-venv\Scripts\python.exe MultiServer.py (Get-ChildItem "$H\playtest\seed-mytest\AP_*.zip" | Sort-Object LastWriteTime | Select-Object -Last 1).FullName --host localhost --port 38281
```

Ready when it prints `server listening on 127.0.0.1:38281`. Leave the window open: it shows every check as it arrives
(`MyTest sent ... to ...`) and the goal (`has completed their goal`). Its save file (`.apsave`) is written next to the
zip, so restarting the server on the same zip continues where you left off.

## 4. Connect the launcher and play
Run `dist\HaloAP-release\HaloAP_launcher.exe`:
- Server address: `ws://localhost:38281` (Enter accepts the default).
- Slot name: the `name:` from your yaml. Password: leave empty.

It then starts MCC. `slot refused: IncompatibleVersion` means the seed needs a newer launcher than the one in `dist`
(seeds with new features raise the minimum version). Rebuild the package with
`powershell -File "$H\tools\package-release.ps1"`, or ask me to.

## 5. Shut down cleanly
In this order: quit MCC from its own menu, close the launcher window, then click the server window and press **Ctrl+C**
(answer `Y` if asked to end the batch job). Closing the server window also stops it.

## 6. Find and stop leftovers
If a server window was closed oddly or you are not sure what is still running:

```powershell
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Select-Object ProcessId, CreationDate, @{n='What';e={$_.CommandLine.Substring(0,[Math]::Min(120,$_.CommandLine.Length))}} | Format-Table -AutoSize -Wrap
```

- A line with `MultiServer.py` is a server; the seed path in it says which one. There are usually two per server
  (a small parent and the real one); stop both.
- `unittest` lines are test runs from the gates. A normal run takes under a minute; one that is hours old is stuck.
- Anything else (other projects' scripts) leave alone.

Stop by id (replace the numbers):

```powershell
12345,12346 | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }
```

Check that the port is free again (no output = nothing listening):

```powershell
Get-NetTCPConnection -LocalPort 38281 -State Listen -ErrorAction SilentlyContinue
```

## 7. Two servers at once
Each server needs its own port: use `--port 38282` for the second one and connect the launcher to
`ws://localhost:38282`.

## Where things are
| What | Where |
|---|---|
| Slot files | `playtest\players-<name>\*.yaml` |
| Seeds and server saves | `playtest\seed-<name>\` (not committed to git) |
| Playtest sheets (what to check) | `playtest\PLAYTEST-*.md` |
| Launcher, DLL, option template | `dist\HaloAP-release\` |
| Mod logs | `%LOCALAPPDATA%\HaloAP\haloap_dll_<time>.log`, `dist\HaloAP-release\haloap_telemetry_*.jsonl` |

Never reuse a throwaway slot name on a real multiworld, and never connect the launcher to someone else's server with
another player's slot name.

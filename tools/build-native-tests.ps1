# Compiles and runs the plain C++ tests in mcc-ap/tests with MSVC. Exit non-zero on build or test failure.
$root = Split-Path $PSScriptRoot -Parent
$vcvars = 'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat'
if (-not (Test-Path $vcvars)) { 'native-tests: vcvars64.bat not found (see docs/TOOLCHAIN.md)'; exit 1 }
$out = "$root\mcc-ap\x64\tests"
New-Item -ItemType Directory -Force $out | Out-Null
$src = "$root\mcc-ap\HaloAP_launcher"
$cmd = "call `"$vcvars`" >nul 2>&1 && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$src`" /I`"$root\mcc-ap\HaloAP_Shared`" /Fe`"$out\test_pipe_protocol.exe`" `"$root\mcc-ap\tests\test_pipe_protocol.cpp`" `"$src\pipe_protocol.cpp`" `"$src\pending_checks.cpp`" `"$src\telemetry_log.cpp`" &&`"$out\test_pipe_protocol.exe`" && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$src`" /I`"$root\mcc-ap\HaloAP_Shared`" /Fe`"$out\test_kill_tracker.exe`" `"$root\mcc-ap\tests\test_kill_tracker.cpp`" `"$src\kill_tracker.cpp`" `"$src\pipe_protocol.cpp`" &&`"$out\test_kill_tracker.exe`""
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$src`" /I`"$src\thirdparty\json\include`" /I`"$root\mcc-ap\HaloAP_Shared`" /Fe`"$out\test_game_progress.exe`" `"$root\mcc-ap\tests\test_game_progress.cpp`" `"$src\game_progress.cpp`" `"$src\kill_tracker.cpp`" `"$src\pipe_protocol.cpp`" && `"$out\test_game_progress.exe`""
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$src`" /Fe`"$out\test_compat.exe`" `"$root\mcc-ap\tests\test_compat.cpp`" `"$src\compat.cpp`" && `"$out\test_compat.exe`""
$dll = "$root\mcc-ap\HaloAP_DLL"
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /Fe`"$out\test_h2_observe.exe`" `"$root\mcc-ap\tests\test_h2_observe.cpp`" `"$dll\pattern_scan.cpp`" && `"$out\test_h2_observe.exe`""
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /Fe`"$out\test_h3_observe.exe`" `"$root\mcc-ap\tests\test_h3_observe.cpp`" && `"$out\test_h3_observe.exe`""
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /Fe`"$out\test_odst_observe.exe`" `"$root\mcc-ap\tests\test_odst_observe.cpp`" && `"$out\test_odst_observe.exe`""
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /Fe`"$out\test_reach_observe.exe`" `"$root\mcc-ap\tests\test_reach_observe.cpp`" && `"$out\test_reach_observe.exe`""
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /I`"$root\mcc-ap\HaloAP_Shared`" /Fe`"$out\test_gen3_lock.exe`" `"$root\mcc-ap\tests\test_gen3_lock.cpp`" && `"$out\test_gen3_lock.exe`""
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /I`"$root\mcc-ap\HaloAP_Shared`" /Fe`"$out\test_gen3_kill.exe`" `"$root\mcc-ap\tests\test_gen3_kill.cpp`" && `"$out\test_gen3_kill.exe`""
$mh = "$dll\minhook\src"   # vendored C sources, so no /WX on this one line (MH_ForgetHook test, QA 8.H3.2 m5)
$cmd += " && cl /nologo /std:c++20 /EHsc /W3 /I`"$dll`" /I`"$dll\minhook`" /I`"$root\mcc-ap\HaloAP_Shared`" /Fe`"$out\test_module_observer.exe`" `"$root\mcc-ap\tests\test_module_observer.cpp`" `"$mh\hook.c`" `"$mh\buffer.c`" `"$mh\trampoline.c`" `"$mh\hde\hde64.c`" && `"$out\test_module_observer.exe`""
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /Fe`"$out\test_effects.exe`" `"$root\mcc-ap\tests\test_effects.cpp`" && `"$out\test_effects.exe`""
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /Fe`"$out\test_effect_native.exe`" `"$root\mcc-ap\tests\test_effect_native.cpp`" && `"$out\test_effect_native.exe`""
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /Fe`"$out\test_skull_live.exe`" `"$root\mcc-ap\tests\test_skull_live.cpp`" && `"$out\test_skull_live.exe`""
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$src`" /I`"$root\mcc-ap\HaloAP_Shared`" /Fe`"$out\test_effect_cursor.exe`" `"$root\mcc-ap\tests\test_effect_cursor.cpp`" `"$src\effect_cursor.cpp`" `"$src\pipe_protocol.cpp`" && `"$out\test_effect_cursor.exe`""
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /Fe`"$out\test_deathlink_logic.exe`" `"$root\mcc-ap\tests\test_deathlink_logic.cpp`" && `"$out\test_deathlink_logic.exe`""
$cmd += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$src`" /Fe`"$out\test_deathlink_policy.exe`" `"$root\mcc-ap\tests\test_deathlink_policy.cpp`" `"$src\deathlink_policy.cpp`" `"$src\deathlink_amnesty.cpp`" && `"$out\test_deathlink_policy.exe`""
# a second cmd line: one command line is limited to 8191 characters
$cmd2 = "call `"$vcvars`" >nul 2>&1"
$cmd2 += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$src`" /Fe`"$out\test_deathlink_amnesty.exe`" `"$root\mcc-ap\tests\test_deathlink_amnesty.cpp`" `"$src\deathlink_amnesty.cpp`" && `"$out\test_deathlink_amnesty.exe`""
$cmd2 += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /Fe`"$out\test_player_reads.exe`" `"$root\mcc-ap\tests\test_player_reads.cpp`" && `"$out\test_player_reads.exe`""
$cmd2 += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /Fe`"$out\test_gen3_live.exe`" `"$root\mcc-ap\tests\test_gen3_live.cpp`" && `"$out\test_gen3_live.exe`""
$cmd2 += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /Fe`"$out\test_gen3_post.exe`" `"$root\mcc-ap\tests\test_gen3_post.cpp`" && `"$out\test_gen3_post.exe`""
$cmd2 += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /Fe`"$out\test_console_log.exe`" `"$root\mcc-ap\tests\test_console_log.cpp`" && `"$out\test_console_log.exe`""
$cmd2 += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$dll`" /I`"$root\mcc-ap\HaloAP_Shared`" /Fe`"$out\test_reach_skull.exe`" `"$root\mcc-ap\tests\test_reach_skull.cpp`" && `"$out\test_reach_skull.exe`""
$cmd2 += " && cl /nologo /std:c++20 /EHsc /W4 /WX /I`"$src`" /Fe`"$out\test_scoped_thread.exe`" `"$root\mcc-ap\tests\test_scoped_thread.cpp`" && `"$out\test_scoped_thread.exe`""
Push-Location $out   # object files land in the cwd
try { $log = cmd /c $cmd 2>&1; $code = $LASTEXITCODE; if ($code -eq 0) { $log = cmd /c $cmd2 2>&1; $code = $LASTEXITCODE } } finally { Pop-Location }
$log | Select-Object -Last 12
if ($code -eq 0) { 'native-tests: build + run OK' } else { "native-tests: FAILED (exit $code)" }
exit $code

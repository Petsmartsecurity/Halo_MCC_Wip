# Fix: halo1.dll hooks after a reload at the same base (2026-12-02)

- Cause: UninstallHalo1Hooks cannot restore bytes of an unmapped module, MinHook kept the entries, the remap at the same base made every MH_CreateHook return MH_ERROR_ALREADY_CREATED.
- Fix: one helper `obs::CreateHalo1Hook` (hooks/module_observer.{h,cpp}); decision logic `obs::DecideCreateStatus` (module_observer_logic.h). ALREADY_CREATED + same halo1 build (PE stamp+size recorded at the last successful install) -> pinned MH_RemoveHook + create again; other build or nothing recorded -> refuse with a console line, hook stays off; other statuses pass through.
- Sites switched: mission_complete, mission_id_lookup, mission_load, chapter_title, skull_hook, kill_hook (actor_died, actor_erase, unit_death via Hook()), effect_native gateway, skull_live start apply, shell_command, shell_level_load (also halo1 targets). Install order unchanged (skull_live first). mission_select_block hooks the MCC exe, not halo1: untouched.
- H2/H3: h2_skull_live and the set_active_skulls hook have no direct MH_CreateHook (they run through ModuleObserver::CreateAndEnable, which already has the same-build recreate / kStaleBuild path), so nothing to change.
- Test: TestCreateStatus in mcc-ap/tests/test_module_observer.cpp. LESSONS.md line added.
- Not verified in the live game (MCC not launched); the helper's MinHook calls are covered by the build and the existing MinHook tests only.

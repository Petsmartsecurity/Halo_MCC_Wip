#pragma once
// Forced-included (/FI) into every C++ translation unit of HaloAP_DLL. <cstdio> goes first so its own declarations and later
// includes (guarded) never see the macro; only the DLL's call sites `printf(...)` are redirected to the console tee.
#ifdef __cplusplus
#include <cstdio>
extern "C++" int HaloAP_Printf(const char* fmt, ...);
#define printf HaloAP_Printf
#endif

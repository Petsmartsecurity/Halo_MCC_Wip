#pragma once
// DLL console tee: every printf in the DLL's own sources goes to the console AND to haloap_dll_<YYYYMMDD-HHMMSS>.log.
// console_log_fi.h (MSVC forced include, see the vcxproj) maps `printf` to HaloAP_Printf for all C++ sources of this project.
#include <windows.h>

int HaloAP_Printf(const char* fmt, ...);
void HaloAP_LogOpen(HMODULE self);   // once at attach; never throws, falls back to console-only
void HaloAP_LogClose();

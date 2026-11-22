@echo off
rem Double-click to start a Halo CE kill-check playtest: local AP server (if not running) + launcher.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\start-playtest.ps1"

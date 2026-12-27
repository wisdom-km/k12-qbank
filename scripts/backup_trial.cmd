@echo off
setlocal
call "%~dp0upgrade_trial.cmd" --backup-only %*
set "RC=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %RC%

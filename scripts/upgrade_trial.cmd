@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0.."
set PYTHONUTF8=1
rem Git for Windows ships openssl. It is not always on PATH.
where openssl >nul 2>&1
if !ERRORLEVEL! NEQ 0 for /f "delims=" %%G in ('where git 2^>nul') do if exist "%%~dpG..\mingw64\bin\openssl.exe" set "PATH=!PATH!;%%~dpG..\mingw64\bin"
set "RUNNER=python"
if defined K12_PYTHON set "RUNNER=%K12_PYTHON%"
if "%~1"=="" (
  "%RUNNER%" "%~dp0upgrade_trial.py" --pull
) else (
  "%RUNNER%" "%~dp0upgrade_trial.py" %*
)
set "RC=!ERRORLEVEL!"
if "%~1"=="" pause
exit /b !RC!

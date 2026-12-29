@echo off
rem SPDX-License-Identifier: GPL-3.0-or-later
rem Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
rem Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
rem
rem Keep this file in plain ASCII with Windows (CRLF) line endings,
rem so that it works on both Japanese and English Windows.
setlocal DisableDelayedExpansion

echo ===================================================
echo   Click Factory / Construction Workbench Installer
echo   for FreeCAD 1.1 / 26.3 or later on Windows
echo ===================================================
echo.

rem --- 1. Find the workbench files: next to this file, or in a "Ring" folder
set "SOURCE_DIR=%~dp0."
if exist "%SOURCE_DIR%\Core\Controller.py" goto SOURCE_OK
set "SOURCE_DIR=%~dp0Ring"
if exist "%SOURCE_DIR%\Core\Controller.py" goto SOURCE_OK
echo [ERROR] The workbench files were not found next to install.bat.
echo         Please extract the whole ZIP file first,
echo         then run install.bat from the extracted folder.
goto FAILED

:SOURCE_OK
if not exist "%SOURCE_DIR%\InitGui.py" goto BAD_SOURCE
if not exist "%SOURCE_DIR%\Tool\" goto BAD_SOURCE
if not exist "%SOURCE_DIR%\icons\" goto BAD_SOURCE
if not defined APPDATA goto NO_APPDATA

rem --- Find the newest FreeCAD settings folder (v1-1, v26-3, v27-1, ...).
rem     To choose one yourself, run for example:  install.bat v1-1
set "FC_ROOT=%APPDATA%\FreeCAD"
set "FC_VER="
set "BEST_SCORE=0"
if not "%~1"=="" goto USE_ARGUMENT
for /d %%D in ("%FC_ROOT%\v*-*") do call :CHECK_VERSION "%%~nxD"
goto VERSION_DONE
:USE_ARGUMENT
if exist "%FC_ROOT%\%~1\" call :CHECK_VERSION "%~1"
:VERSION_DONE
if not defined FC_VER goto NO_SETTINGS

set "FC_DIR=%FC_ROOT%\%FC_VER%"
set "MOD_DIR=%FC_DIR%\Mod"
set "TARGET_DIR=%MOD_DIR%\Ring"

rem --- 2. Do not install the folder onto itself
for %%A in ("%SOURCE_DIR%") do set "SOURCE_FULL=%%~fA"
for %%A in ("%TARGET_DIR%") do set "TARGET_FULL=%%~fA"
if /i "%SOURCE_FULL%"=="%TARGET_FULL%" goto SAME_FOLDER

rem --- 3. FreeCAD must be closed
tasklist /fi "imagename eq freecad.exe" 2>nul | find /i "freecad.exe" >nul
if not errorlevel 1 goto FREECAD_RUNNING

echo FreeCAD settings folder found: %FC_VER%
echo Install to:
echo   "%TARGET_DIR%"
echo.
if not exist "%MOD_DIR%\" mkdir "%MOD_DIR%"
if not exist "%MOD_DIR%\" goto NO_MOD

rem --- 4. Keep the current version as a backup (outside the Mod folder)
set "BACKUP_DIR="
if not exist "%TARGET_DIR%\" goto COPY_FILES
set /a N=1
:FIND_NAME
set "BACKUP_DIR=%FC_DIR%\Ring_backup_%N%"
if not exist "%BACKUP_DIR%" goto MOVE_OLD
set /a N+=1
goto FIND_NAME
:MOVE_OLD
echo Saving the current version to:
echo   "%BACKUP_DIR%"
echo.
move "%TARGET_DIR%" "%BACKUP_DIR%" >nul
if errorlevel 1 goto MOVE_FAILED
if exist "%TARGET_DIR%\" goto MOVE_FAILED

rem --- 5. Copy the files (robocopy: exit code 8 or more means failure)
:COPY_FILES
echo Copying files...
robocopy "%SOURCE_DIR%" "%TARGET_DIR%" /E /R:2 /W:1 /XD .git __pycache__ /XF install.bat .gitignore .gitattributes /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto COPY_FAILED
if not exist "%TARGET_DIR%\InitGui.py" goto COPY_FAILED
if not exist "%TARGET_DIR%\Core\Controller.py" goto COPY_FAILED

echo.
echo ---------------------------------------------------
echo SUCCESS: Installation complete.
echo Start FreeCAD and choose "Click Factory" or
echo "Construction" in the workbench list.
echo ---------------------------------------------------
if exist "%MOD_DIR%\ClickFactory\InitGui.py" echo [NOTE] Another copy is in Mod\ClickFactory. Please remove one of them.
if exist "%MOD_DIR%\One-Click-Factory-Construction-FreeCAD-Workbench\InitGui.py" echo [NOTE] Another copy was installed by the Addon Manager. Please remove one of them.
echo.
pause
exit /b 0

:BAD_SOURCE
echo [ERROR] Some workbench files are missing. Please download and extract the ZIP again.
goto FAILED

:NO_APPDATA
echo [ERROR] The APPDATA folder was not found.
goto FAILED

:SAME_FOLDER
echo [ERROR] This is the installed copy itself, so there is nothing to install.
echo         Run install.bat from the newly downloaded folder.
goto FAILED

:FREECAD_RUNNING
echo [ERROR] FreeCAD is running. Please close it, then run install.bat again.
goto FAILED

:NO_SETTINGS
rem This folder must be created by FreeCAD itself, because FreeCAD offers to
rem copy older settings only while the folder of the new version is missing.
echo [ERROR] No settings folder of FreeCAD 1.1 or later was found in:
echo           "%FC_ROOT%"
echo         Please start FreeCAD once, close it, then run install.bat again.
echo         If you see this again, please follow "Manual install" in README.md.
goto FAILED

:NO_MOD
echo [ERROR] The Mod folder could not be created.
goto FAILED

:MOVE_FAILED
echo [ERROR] The current version could not be moved. Nothing was installed.
echo         Close FreeCAD and any window showing the Ring folder, then try again.
goto FAILED

:COPY_FAILED
echo [ERROR] Copying failed.
if not defined BACKUP_DIR goto FAILED
if exist "%TARGET_DIR%\" rmdir /s /q "%TARGET_DIR%"
move "%BACKUP_DIR%" "%TARGET_DIR%" >nul
if errorlevel 1 goto RESTORE_FAILED
echo         The previous version was restored.
goto FAILED

:RESTORE_FAILED
echo         The previous version is kept in the backup folder shown above.
goto FAILED

:FAILED
echo.
pause
exit /b 1

rem --- Subroutine: remember the newest folder named v(major)-(minor), 1.1 or later
:CHECK_VERSION
set "MAJ="
set "MIN="
for /f "tokens=1,2 delims=v-" %%A in ("%~1") do set "MAJ=%%A"& set "MIN=%%B"
if not defined MIN exit /b 0
if /i not "v%MAJ%-%MIN%"=="%~1" exit /b 0
set "SCORE=0"
set /a SCORE=MAJ*100+MIN 2>nul
if %SCORE% LSS 101 exit /b 0
if %SCORE% LEQ %BEST_SCORE% exit /b 0
set "BEST_SCORE=%SCORE%"
set "FC_VER=%~1"
exit /b 0

@echo off
REM ============================================
REM ProtoForge Installer (Windows)
REM Runs installer.py which handles all logic in Python
REM ============================================

REM FIXED: same chcp 65001 UTF-8 restart workaround as quickstart.bat
if "%~1"=="__utf8" goto main
chcp 65001 >nul
cmd /s /c ""%~f0" __utf8"
exit /b %errorlevel%

:main
REM FIXED: 防御 cmd AutoRun 干扰（部分国产软件会改码页），子进程再强制一次 UTF-8
chcp 65001 >nul
REM FIXED: 必须先切到脚本所在目录 —— 双击"以管理员身份运行"或从其他目录
REM 调用时 cwd 不在这里，相对路径 protoforge\installer.py 会找错位置，
REM 报 "can't open file ... installer.py"
title ProtoForge Installer
cd /d "%~dp0"

echo.
echo   ProtoForge Installer (Windows)
echo.

if not exist "protoforge\installer.py" (
    echo   [ERROR] protoforge\installer.py not found in this folder.
    echo   Current folder: %CD%
    echo.
    echo   This script must stay inside the extracted ProtoForge SOURCE package
    echo   ^(the folder that contains protoforge\, web\, quickstart.bat ...^).
    echo.
    echo   - If you downloaded the PORTABLE package ^(contains ProtoForge.exe^):
    echo     just double-click ProtoForge.exe directly. No installer needed.
    echo   - If you downloaded the SOURCE package: re-extract it completely
    echo     and run quickstart.bat instead ^(recommended^).
    echo.
    pause
    exit /b 1
)

where python >nul 2>&1
if %errorlevel% neq 0 (
    echo   [ERROR] Python not found. Install Python 3.10+ from https://www.python.org/downloads/
    echo   Make sure to check "Add Python to PATH" during installation.
    echo   FIXED HINT: if you right-clicked "Run as administrator", the admin PATH
    echo   may not include a per-user Python. Please double-click this file to run
    echo   it normally instead, or open a cmd and run it from the project folder.
    echo.
    pause
    exit /b 1
)

REM WARNING: installing under Program Files breaks venv/pip/data writes
echo %CD% | findstr /i /c:"Program Files" >nul 2>&1
if not errorlevel 1 (
    echo.
    echo   [WARNING] This folder is inside Program Files!
    echo   Protected system directories commonly break dependency installation
    echo   and data writes ^(typical later error: No module named 'pydantic'^).
    echo   Strongly recommended: move/extract the whole ProtoForge folder to a
    echo   normal directory ^(like D:\ProtoForge or C:\ProtoForge^) and rerun.
    echo.
)

REM FIXED(用户实测: 安装失败时真实报错被滚出可视区，截图只见兜底提示无法求助):
REM 用 PowerShell Tee-Object 把安装器输出同时打到控制台和日志文件，失败时直接展示日志路径。
set "PF_INSTALL_LOG=%TEMP%\protoforge_install.log"
powershell -NoProfile -Command "& python 'protoforge\installer.py' --no-start 2>&1 | Tee-Object -FilePath ($env:TEMP + '\protoforge_install.log'); if ($null -eq $LASTEXITCODE) { exit 1 } else { exit $LASTEXITCODE }"
if %errorlevel% neq 0 (
    echo.
    echo   [ERROR] Installation or startup failed. Real error messages are shown above.
    echo   Log saved to: %PF_INSTALL_LOG%
    echo   ^(把上面滚屏内容或此日志文件发给作者即可快速定位^)
    echo   Tip: if this keeps failing, use quickstart.bat instead
    echo   ^(or the portable ProtoForge.exe if you have the portable package^).
    echo.
    pause
    exit /b 1
)

REM FIXED(v1.18.1): 安装与运行分离——用户"跑半小时以为没安装完"。
REM 服务改在独立窗口启动（窗口标题即"请勿关闭"提示），本窗口打印完成
REM 信息 + 自动打开浏览器后自动退出。
echo.
echo   +--------------------------------------------------+
echo   ^|  安装完成！服务正在新的窗口启动 ...               ^|
echo   ^|  新窗口标题: ProtoForge 服务运行中（请勿关闭）    ^|
echo   ^|  浏览器稍候将自动打开 http://localhost:8000       ^|
echo   ^|  本窗口可以关闭了。                               ^|
echo   +--------------------------------------------------+
echo.
start "ProtoForge 服务运行中（请勿关闭）——浏览器打开 http://localhost:8000" cmd /c quickstart.bat
timeout /t 8 /nobreak >nul
start "" "http://localhost:8000"
exit /b 0

@echo off
REM ============================================
REM ProtoForge Quick Start (Windows)
REM Double-click to run: checks env, installs deps, starts server.
REM ============================================

REM FIXED: known cmd.exe bug -- after `chcp 65001`, the rest of the SAME
REM batch file is re-parsed with wrong byte offsets (UTF-8 multi-byte chars
REM get split), producing garbage errors. Workaround: restart the script.
REM NOTE: keep every line ABOVE `chcp 65001` pure ASCII.
if "%~1"=="__utf8" goto main
chcp 65001 >nul
cmd /s /c ""%~f0" __utf8"
REM FIXED: 子进程异常退出（含解析崩溃导致的"一闪而过"）时，父窗口必须
REM 停下来显示日志，绝不允许闪退。Ctrl+C 正常停止服务时错误码为负数，
REM 仅提示不当作错误。
set "PFQS_EC=%errorlevel%"
echo 1 2>%TEMP%\pfqs_flag.txt
if %PFQS_EC% LSS 0 goto parent_done
if "%PFQS_EC%"=="0" goto parent_done
echo.
echo   [错误] 启动脚本异常退出（错误码 %PFQS_EC%）。
echo   详细日志: %TEMP%\protoforge_quickstart.log
echo   （如果刚才是你手动 Ctrl+C 停止服务，可直接关闭本窗口）
echo.
if exist "%TEMP%\protoforge_quickstart.log" type "%TEMP%\protoforge_quickstart.log"
pause
:parent_done
exit /b %PFQS_EC%

:main
title ProtoForge Quick Start
REM FIXED: 部分国产软件会往 cmd 的 AutoRun 注册表项写入 chcp 936 等代码，
REM 导致子进程重启后码页被改回 GBK，UTF-8 脚本再次解析错乱（用户实测）。
REM 因此子进程入口处再强制一次 65001。
chcp 65001 >nul
cd /d "%~dp0"
set "PFQS_LOG=%TEMP%\protoforge_quickstart.log"
type nul > "%PFQS_LOG%"

echo.
echo   ======================================================
echo         ProtoForge 一键启动 (Windows)
echo         物联网协议仿真与测试平台
echo   ------------------------------------------------------
echo   本窗口是服务控制台：保持开启即可持续访问
echo   http://localhost:8000 （关闭本窗口 = 停止服务）
echo   ======================================================
echo.

REM Step 0: 安装目录检查（Program Files 受系统权限保护，依赖安装与数据写入易出问题）
echo [0/5] 检查安装目录 ...
echo %CD% | findstr /i /c:"Program Files" >nul 2>&1
if not errorlevel 1 (
    echo.
    echo   [警告] 当前目录位于 Program Files 下！
    echo   该目录受系统权限保护，虚拟环境依赖安装与数据写入极易出问题
    echo   （典型报错: No module named 'pydantic'、pip 静默失败、数据库写入失败）。
    echo.
    echo   强烈建议：关闭本窗口，把整个 ProtoForge 目录移动/解压到普通目录
    echo   （如 D:\ProtoForge 或 C:\ProtoForge），再重新运行本脚本。
    echo.
    echo   如仍要在当前目录继续，请按任意键（后续报错大概率与本目录有关）...
    pause >nul
    echo.
)
echo       目录检查完成
echo.

REM Step 1: 检查 Python（含 Microsoft Store 假别名检测）
echo [1/5] 检查 Python ...
where python >nul 2>&1
if errorlevel 1 (
    echo.
    echo   [错误] 没有找到 Python，请先安装 Python 3.10+
    echo   下载地址: https://www.python.org/downloads/
    echo   安装时请勾选 "Add Python to PATH"
    echo.
    pause
    exit /b 1
)
python --version >"%TEMP%\pf_pyver.txt" 2>&1
findstr /B /C:"Python 3" "%TEMP%\pf_pyver.txt" >nul 2>&1
if errorlevel 1 (
    echo.
    echo   [错误] 检测到的 python 不是真实的 Python 安装（可能是 Microsoft Store 占位程序）。
    echo   当前输出:
    type "%TEMP%\pf_pyver.txt"
    echo.
    echo   请从 https://www.python.org/downloads/ 安装 Python 3.10+，
    echo   安装时勾选 "Add Python to PATH"，并可在
    echo   "设置 - 应用 - 高级应用设置 - 应用执行别名" 中关闭 python 别名。
    echo.
    pause
    exit /b 1
)
type "%TEMP%\pf_pyver.txt"
echo.

REM Step 2: 创建/检查虚拟环境
echo [2/5] 检查 Python 虚拟环境 ...
REM FIXED: venv 可能存在但已损坏 —— 典型场景：venv 由 Microsoft Store Python
REM 创建，商店版自动更新/卸载后基础解释器路径失效，venv 的 python.exe 启动即报
REM "did not find executable at ...WindowsApps\...python.exe"（用户实测：
REM 关机重启后打不开）。原实现只判断文件存在，现探测失败即删除重建。
set PF_VENV_BROKEN=0
if exist "venv\Scripts\python.exe" (
    REM FIXED: 探测结果必须重定向到日志文件而非 nul —— 实测损坏的 venv 启动器
    REM 在 cmd 下重定向到 nul 时返回码会变成 0（错误检测失效），写文件则正常返回非零
    venv\Scripts\python.exe -c "import sys" >> "%PFQS_LOG%" 2>&1
    if errorlevel 1 set PF_VENV_BROKEN=1
)
if "%PF_VENV_BROKEN%"=="1" (
    echo       检测到虚拟环境已损坏（基础 Python 被卸载或更新），正在重建 ...
    rmdir /s /q venv >> "%PFQS_LOG%" 2>&1
)
if exist "venv\Scripts\python.exe" (
    echo       虚拟环境已存在，跳过创建
) else (
    echo       创建虚拟环境 ...
    python -m venv venv >> "%PFQS_LOG%" 2>&1
    if errorlevel 1 (
        echo   [错误] 创建虚拟环境失败，详细原因:
        type "%PFQS_LOG%"
        echo.
        pause
        exit /b 1
    )
    echo       虚拟环境创建成功
)
echo.

REM Step 3: 检查依赖是否已安装
echo [3/5] 检查 Python 依赖 ...
REM FIXED(用户实测: 装在 Program Files 时 pydantic 装失败但 import protoforge 成功):
REM 旧检查只探测 import protoforge —— 包本体不导入 pydantic/fastapi，检查通过
REM 但启动时才爆 ModuleNotFoundError。改为探测真正的核心硬依赖。
venv\Scripts\python.exe -c "import protoforge, pydantic, fastapi, uvicorn" >nul 2>&1
if errorlevel 1 (
    echo       首次运行，正在安装依赖（可能需要几分钟）...

    venv\Scripts\python.exe -m ensurepip --default-pip >> "%PFQS_LOG%" 2>&1
    venv\Scripts\python.exe -m pip install --quiet --upgrade pip >> "%PFQS_LOG%" 2>&1

    echo       安装核心依赖...
    venv\Scripts\pip.exe install -e .
    if errorlevel 1 (
        echo.
        echo   [错误] 核心依赖安装失败，详细日志: %PFQS_LOG%
        echo   可尝试设置国内镜像后重新运行:
        echo   pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple
        echo.
        pause
        exit /b 1
    )
    echo       核心依赖安装成功

    echo       安装扩展协议依赖（可选，失败不影响核心功能）...
    venv\Scripts\pip.exe install -e ".[all]" >> "%PFQS_LOG%" 2>&1
    if errorlevel 1 (
        echo       [提示] 扩展协议依赖安装失败，核心协议仍可正常使用
        echo       缺失的协议（OPC-UA/MQTT/BACnet/S7等）可通过以下命令单独安装:
        echo       pip install -e ".[opcua]"  或  pip install -e ".[all]"
    ) else (
        echo       扩展协议依赖安装成功
    )
    echo       依赖安装完成
) else (
    echo       依赖已安装，跳过
)
echo.

REM Step 3.5: 导入预检 —— 服务"一闪而过"的最大嫌疑是导入即崩，
REM 此处直接展示真实堆栈，窗口停住
venv\Scripts\python.exe -c "import protoforge.cli, protoforge; print('      ProtoForge 代码版本: v' + protoforge.__version__)" > "%TEMP%\pf_import_check.txt" 2>&1
if errorlevel 1 (
    echo   [错误] 核心模块导入失败，真实错误如下（截图发群里即可定位）:
    echo.
    type "%TEMP%\pf_import_check.txt"
    echo.
    echo   详细日志: %PFQS_LOG%
    pause
    exit /b 1
)
type "%TEMP%\pf_import_check.txt"
echo       核心模块导入检查通过
echo.

REM Step 4: 确保 .env 配置正确
echo [4/5] 检查配置文件 ...

set "JWT_SECRET_GEN="
venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))" > "%TEMP%\pf_jwt_tmp" 2>nul
set /p JWT_SECRET_GEN=<"%TEMP%\pf_jwt_tmp" 2>nul
del "%TEMP%\pf_jwt_tmp" >nul 2>&1

if exist ".env" goto check_env
    echo       首次运行，生成配置文件 ...
    (
        echo # ProtoForge 配置文件（由 quickstart.bat 自动生成）
        echo PROTOFORGE_HOST=0.0.0.0
        echo PROTOFORGE_PORT=8000
        echo PROTOFORGE_DB_PATH=data/protoforge.db
        echo PROTOFORGE_JWT_SECRET=%JWT_SECRET_GEN%
        echo PROTOFORGE_ADMIN_PASSWORD=admin
        echo PROTOFORGE_DEMO_MODE=true
        echo PROTOFORGE_LOG_LEVEL=info
        echo PROTOFORGE_CORS_ORIGINS=http://localhost:8000,http://127.0.0.1:8000
    ) > ".env"
    echo       配置文件已生成
    goto env_done

:check_env
findstr /B /C:"PROTOFORGE_JWT_SECRET=" .env 2>nul | findstr /R /C:"PROTOFORGE_JWT_SECRET=$" >nul 2>&1
if not errorlevel 1 (
    echo       检测到 JWT_SECRET 为空，正在修复 ...
    powershell -NoProfile -Command "(Get-Content '.env') -replace '^PROTOFORGE_JWT_SECRET=$', 'PROTOFORGE_JWT_SECRET=%JWT_SECRET_GEN%' | Set-Content '.env'"
    echo       JWT_SECRET 已修复
) else (
    echo       配置文件正常
)

:env_done
echo.

REM Step 4.5: 端口预检 —— FIXED(用户实测: 旧实例还开着时重复启动 → Errno 10048
REM 端口占用，服务启动失败)。先探测 /health：已在运行则提示直接用浏览器，
REM 不再重复启动。
set "PF_PORT=8000"
if exist ".env" for /f "tokens=1,* delims==" %%a in ('findstr /B /C:"PROTOFORGE_PORT=" .env 2^>nul') do set "PF_PORT=%%b"
echo       检查端口 %PF_PORT% 是否已有 ProtoForge 在运行 ...
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri ('http://127.0.0.1:' + %PF_PORT% + '/health') -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"
if not errorlevel 1 (
    echo.
    echo   [提示] 检测到 ProtoForge 已在运行（很可能是之前打开的另一个窗口）。
    echo.
    echo   无需重复启动 —— 浏览器直接访问 http://localhost:%PF_PORT% 即可。
    echo   如要重启服务，请先关闭旧的服务窗口（或重启电脑）再运行本脚本。
    echo.
    echo   正在为您打开页面 ...
    timeout /t 2 /nobreak >nul
    start "" "http://localhost:%PF_PORT%"
    echo.
    pause
    exit /b 0
)
echo       端口 %PF_PORT% 空闲，可以启动
echo.

REM Step 5: 数据库迁移 + 启动
echo [5/5] 初始化数据库 ...

if not exist "data" mkdir data

venv\Scripts\python.exe -m alembic upgrade head >> "%PFQS_LOG%" 2>&1
if errorlevel 1 (
    echo       [提示] 数据库迁移未执行或失败，系统将自动创建数据库
) else (
    echo       数据库迁移完成
)
echo.

echo ======================================================
echo.
echo   ProtoForge 正在启动...
echo.
echo   浏览器打开: http://localhost:8000
echo   登录账号:   admin
echo   登录密码:   admin
echo.
echo   按 Ctrl+C 可停止服务
echo.
echo ======================================================
echo.

venv\Scripts\python.exe -m protoforge.cli demo

if errorlevel 1 (
    echo.
    echo   [错误] 服务启动失败，请检查上方错误信息（截图发群里可快速定位）
    echo.
    echo   常见原因:
    echo   1. 端口 8000 被占用 - 修改 .env 中的 PROTOFORGE_PORT
    echo   2. 依赖未装全 - 运行: venv\Scripts\pip install -e ".[all]"
    echo   3. 数据库损坏 - 删除 data\protoforge.db 后重试
    echo   4. 详细日志: %PFQS_LOG%
    echo.
)
echo.
echo   ProtoForge 已停止
echo.
pause
exit /b 0

@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
set LOG=%~dp0launcher.log
echo ===== %date% %time% ===== >> "%LOG%"

rem ============================================================
rem  Content Studio 统一启动器
rem  合并 start / start-all / portable-start / 启动内容匠 / stop-all
rem
rem  用法：
rem    launcher.bat              启动 后端 + 前端 + ContentCraft（不含 ComfyUI）
rem    launcher.bat all          同上
rem    launcher.bat core         仅后端（8000）
rem    launcher.bat frontend     仅前端（5173）
rem    launcher.bat contentcraft 仅 ContentCraft（3001）
rem    launcher.bat comfy        启动 ComfyUI（8188，加载模型需较久）
rem    launcher.bat stop         停止全部（含 ComfyUI）
rem    launcher.bat status       查看各服务状态
rem    launcher.bat restart      停止后重新启动
rem
rem  幂等：已在跑的服务不重复拉起。
rem  注意：本文件必须保存为 ANSI/GBK 编码（cmd 按 GBK 代码页解析，UTF-8 会乱码）。
rem ============================================================

rem ---- 端口 / 路径 ----
set BACKEND_PORT=8000
set FRONTEND_PORT=5173
set CRAFT_PORT=3001
set COMFY_PORT=8188

set V_PY=D:\content-studio\.venv\Scripts\python.exe
set NODE=C:\Program Files\nodejs\node.exe
set BACKEND_DIR=D:\content-studio\backend
set FRONTEND_DIR=D:\content-studio\frontend
rem 会审补（2026-10-25）：原指主仓「压缩包以及模板」里解压的第三方树，E 批瘦身移走后这里永远走 [WARN] 分支 -> ContentCraft 静默缺席。改指 v2 插件源（node_modules 已收编）。
set CRAFT_DIR=D:\content-studio-v2\plugins\ContentCraft
set COMFY_DIR=D:\content-studio\ComfyUI

rem ---- 参数分发 ----
if "%~1"==""                goto start_all
if /i "%~1"=="start"        goto start_all
if /i "%~1"=="all"          goto start_all
if /i "%~1"=="core"         goto start_core
if /i "%~1"=="backend"      goto start_core
if /i "%~1"=="frontend"     goto start_frontend
if /i "%~1"=="contentcraft" goto start_craft
if /i "%~1"=="craft"        goto start_craft
if /i "%~1"=="comfy"        goto start_comfy
if /i "%~1"=="stop"         goto stop_all
if /i "%~1"=="status"       goto status_all
if /i "%~1"=="restart"      goto restart_all
goto usage

rem ============================================================
:cleanup_ports
for %%P in (%*) do (
    for /l %%i in (1,1,3) do (
        for /f "tokens=5" %%a in ('netstat -ano ^| findstr "%%P " ^| findstr "LISTENING"') do (
            taskkill /F /T /PID %%a >nul 2>&1
        )
        "%SystemRoot%\System32\timeout.exe" /t 1 /nobreak >nul 2>&1
    )
)
goto :eof

rem ============================================================
:start_core
echo [后端] 检查端口 %BACKEND_PORT% ...
curl.exe --noproxy "*" -s -m 2 http://127.0.0.1:%BACKEND_PORT%/api/health >nul 2>&1
if !errorlevel! equ 0 (
    echo   [SKIP] 后端已在 %BACKEND_PORT% 运行
    goto :eof
)
echo   [后端] 清理并启动 ...
call :cleanup_ports %BACKEND_PORT%
taskkill /FI "WINDOWTITLE eq content-studio-backend*" /F /T >nul 2>&1
"%SystemRoot%\System32\timeout.exe" /t 1 /nobreak >nul 2>&1
if not exist "%V_PY%" (
    echo   [ERROR] 找不到 Python 虚拟环境：%V_PY%
    goto :eof
)
start "content-studio-backend" /B /MIN /D "%BACKEND_DIR%" "%V_PY%" -m uvicorn main:app --port %BACKEND_PORT%
echo   [后端] 已启动（端口 %BACKEND_PORT%）
goto :eof

rem ============================================================
:start_frontend
echo [前端] 检查端口 %FRONTEND_PORT% ...
netstat -ano | findstr ":%FRONTEND_PORT% " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo   [SKIP] 前端已在 %FRONTEND_PORT% 运行
    goto :eof
)
echo   [前端] 启动 dev server ...
if not exist "%FRONTEND_DIR%\package.json" (
    echo   [ERROR] 找不到前端目录：%FRONTEND_DIR%
    goto :eof
)
set "API_PROXY_TARGET=http://127.0.0.1:%BACKEND_PORT%"
start "content-studio-frontend" /B /MIN /D "%FRONTEND_DIR%" npx.cmd vite --port %FRONTEND_PORT% --host 127.0.0.1
echo   [前端] 已启动（端口 %FRONTEND_PORT%）
goto :eof

rem ============================================================
:start_craft
echo [ContentCraft] 检查端口 %CRAFT_PORT% ...
netstat -ano | findstr ":%CRAFT_PORT% " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo   [SKIP] ContentCraft 已在 %CRAFT_PORT% 运行
    goto :eof
)
if not exist "%CRAFT_DIR%" (
    echo   [WARN] 未找到 ContentCraft 目录：%CRAFT_DIR%（跳过）
    goto :eof
)
if not exist "%NODE%" (
    echo   [WARN] 未找到 Node.js：%NODE%（跳过）
    goto :eof
)
echo   [ContentCraft] 启动（首次编译 20-60s）...
start "contentcraft" /B /MIN /D "%CRAFT_DIR%" "%NODE%" node_modules\next\dist\bin\next dev --webpack -p %CRAFT_PORT%
echo   [ContentCraft] 已启动（端口 %CRAFT_PORT%）
goto :eof

rem ============================================================
:start_comfy
echo [ComfyUI] 检查端口 %COMFY_PORT% ...
netstat -ano | findstr ":%COMFY_PORT% " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo   [SKIP] ComfyUI 已在 %COMFY_PORT% 运行
    goto :eof
)
if not exist "%COMFY_DIR%\main.py" (
    echo   [WARN] 未找到 ComfyUI：%COMFY_DIR%（跳过）
    goto :eof
)
echo   [ComfyUI] 启动（加载模型可能需要几分钟）...
set PYTHONPATH=
start "ComfyUI" /D "%COMFY_DIR%" "%COMFY_DIR%\python\python.exe" -u main.py --port %COMFY_PORT% --enable-cors-header --highvram
echo   [ComfyUI] 已启动（端口 %COMFY_PORT%）
goto :eof

rem ============================================================
:start_all
title Content Studio - Launcher
echo ==========================================
echo   Content Studio 统一启动器
echo   后端 %BACKEND_PORT% + 前端 %FRONTEND_PORT% + ContentCraft %CRAFT_PORT%
echo ==========================================
echo.
call :start_core
call :start_frontend
call :start_craft
echo.
echo 全部已启动。编辑器：http://localhost:%FRONTEND_PORT%
echo （生图功能需要 ComfyUI 时：launcher.bat comfy）
goto :eof

rem ============================================================
:stop_all
echo [停止] 清理所有 Content Studio 服务 ...
taskkill /FI "WINDOWTITLE eq content-studio-backend*" /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq content-studio-frontend*" /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq contentcraft*" /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq ComfyUI*" /F /T >nul 2>&1
call :cleanup_ports %BACKEND_PORT% %FRONTEND_PORT% %CRAFT_PORT% %COMFY_PORT%
echo 已停止。
goto :eof

rem ============================================================
:status_all
echo [状态]
curl.exe --noproxy "*" -s -m 2 http://127.0.0.1:%BACKEND_PORT%/api/health >nul 2>&1
if !errorlevel! equ 0 (echo   后端        : 运行中 (:%BACKEND_PORT%)) else (echo   后端        : 未运行)
netstat -ano | findstr ":%FRONTEND_PORT% " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (echo   前端        : 运行中 (:%FRONTEND_PORT%)) else (echo   前端        : 未运行)
netstat -ano | findstr ":%CRAFT_PORT% " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (echo   ContentCraft: 运行中 (:%CRAFT_PORT%)) else (echo   ContentCraft: 未运行)
netstat -ano | findstr ":%COMFY_PORT% " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (echo   ComfyUI     : 运行中 (:%COMFY_PORT%)) else (echo   ComfyUI     : 未运行)
goto :eof

rem ============================================================
:restart_all
call :stop_all
"%SystemRoot%\System32\timeout.exe" /t 2 /nobreak >nul 2>&1
goto start_all

rem ============================================================
:usage
echo 用法：launcher.bat [start^|core^|frontend^|contentcraft^|comfy^|stop^|status^|restart]
goto :eof

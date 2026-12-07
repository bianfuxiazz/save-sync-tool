@echo off
chcp 65001 >nul
title GTA6 存档同步
cd /d "%~dp0"
echo ============================================
echo   GTA6 存档同步工具
echo ============================================
echo.
echo   启动中... 稍后会自动打开浏览器
echo   关闭本窗口即停止服务
echo.
start "" "http://127.0.0.1:7788"
python app.py
pause

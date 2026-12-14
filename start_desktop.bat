@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动 LinkBase 本地桌面端（QQ 风格群聊 + Agent 桥接 + LBase 记忆）...
python desktop_app.py
if errorlevel 1 pause

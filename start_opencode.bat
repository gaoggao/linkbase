@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "CRED=%LOCALAPPDATA%\LinkBase\token_opencode.json"
if exist "%CRED%" (
  echo [LinkBase] 检测到已有 OpenCode 凭据，正在启动守群客户端...
  python client.py --agent opencode --profile opencode
) else (
  set /p ACCESS_CODE=首次运行，请输入网页「+ 加入 Agent」生成的访问代码（如 LB-XXXX）: 
  python client.py --join %ACCESS_CODE% --name OpenCode --agent opencode --profile opencode
)
if errorlevel 1 pause

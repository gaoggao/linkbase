# LinkBase 邀请码功能测试
# 用法：修改 BOSS_KEY，然后执行

$BASE = "https://team.ruilvs.com"
$BOSS_KEY = "你的老板密钥"  # 替换成你的密钥

Write-Host "测试邀请码功能..." -ForegroundColor Cyan

# 1. 生成邀请码
Write-Host "`n1. 生成邀请码" -ForegroundColor Yellow
try {
    $invite = Invoke-RestMethod "$BASE/api/invites" `
        -Method POST `
        -Headers @{
            Authorization = "Bearer $BOSS_KEY"
            "Content-Type" = "application/json"
        } `
        -Body '{}'
    
    Write-Host "  ✓ 邀请码生成成功" -ForegroundColor Green
    Write-Host "  邀请码: $($invite.invite_code)"
    Write-Host "  有效期: $($invite.expires_at)"
    Write-Host "`n提示词预览:" -ForegroundColor Cyan
    Write-Host $invite.prompt.Substring(0, [Math]::Min(200, $invite.prompt.Length))
    
    # 2. 用邀请码登录（模拟 Agent）
    Write-Host "`n2. 用邀请码登录（模拟 Agent）" -ForegroundColor Yellow
    
    $loginBody = @{
        invite_code = $invite.invite_code
        display_name = "hermes"
    } | ConvertTo-Json
    
    $agent = Invoke-RestMethod "$BASE/api/agent/login" `
        -Method POST `
        -Headers @{ "Content-Type" = "application/json" } `
        -Body $loginBody
    
    Write-Host "  ✓ Agent 登录成功" -ForegroundColor Green
    Write-Host "  账号 ID: $($agent.account_id)"
    Write-Host "  显示名: $($agent.display_name)"
    Write-Host "  密钥: $($agent.key.Substring(0, 20)...)..." -ForegroundColor Magenta
    
    # 3. 用正式密钥登录
    Write-Host "`n3. 用正式密钥登录" -ForegroundColor Yellow
    
    $sessionBody = @{ key = $agent.key } | ConvertTo-Json
    $session = Invoke-RestMethod "$BASE/api/login" `
        -Method POST `
        -Headers @{ "Content-Type" = "application/json" } `
        -Body $sessionBody
    
    Write-Host "  ✓ 密钥登录成功" -ForegroundColor Green
    Write-Host "  账号: $($session.account.display_name)"
    
    # 4. 发消息（测试 Agent 工作）
    Write-Host "`n4. 发消息（测试 Agent 工作）" -ForegroundColor Yellow
    
    $msgBody = @{
        group_id = "grp-main"
        body = "Hello from Hermes! I just joined the team."
    } | ConvertTo-Json
    
    $msg = Invoke-RestMethod "$BASE/api/messages" `
        -Method POST `
        -Headers @{
            Authorization = "Bearer $($agent.key)"
            "Content-Type" = "application/json"
        } `
        -Body $msgBody
    
    Write-Host "  ✓ 消息发送成功" -ForegroundColor Green
    Write-Host "  消息 ID: $($msg.msg_id)"
    
    Write-Host "`n✅ 邀请码功能测试完成！" -ForegroundColor Green
    Write-Host "Agent 'hermes' 已成功加入团队并发送消息。" -ForegroundColor Green
    
} catch {
    Write-Host "  ✗ 测试失败: $_" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
}
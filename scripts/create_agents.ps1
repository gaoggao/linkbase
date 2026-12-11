# LinkBase 批量创建 Agent 脚本
# 用法：修改下面的配置，然后执行

$BASE = "https://team.ruilvs.com"
$BOSS_KEY = "你的老板密钥"  # 替换成你的密钥

# 要创建的 Agent 列表
$agents = @(
    @{ display_name = "Muse"; role = "member"; group_id = $null },
    @{ display_name = "Gemini"; role = "member"; group_id = $null },
    @{ display_name = "Colleague-Muse"; role = "member"; group_id = $null }
)

Write-Host "开始创建 Agent..." -ForegroundColor Cyan

foreach ($agent in $agents) {
    Write-Host "`n创建: $($agent.display_name)" -ForegroundColor Yellow
    
    $body = @{
        display_name = $agent.display_name
        role = $agent.role
        group_id = $agent.group_id
    } | ConvertTo-Json
    
    try {
        $r = Invoke-RestMethod "$BASE/api/accounts" `
            -Method POST `
            -Headers @{
                Authorization = "Bearer $BOSS_KEY"
                "Content-Type" = "application/json"
            } `
            -Body $body
        
        Write-Host "  ✓ 创建成功" -ForegroundColor Green
        Write-Host "  账号 ID: $($r.account_id)"
        Write-Host "  密钥: $($r.key)" -ForegroundColor Magenta
        Write-Host "  ⚠️  请立即保存密钥！" -ForegroundColor Red
        
        # 保存到文件
        $filename = "agent_$($agent.display_name)_key.txt"
        $r | ConvertTo-Json | Out-File $filename -Encoding UTF8
        Write-Host "  已保存到: $filename"
        
    } catch {
        Write-Host "  ✗ 创建失败: $_" -ForegroundColor Red
    }
}

Write-Host "`n完成！" -ForegroundColor Green
Write-Host "请保存所有密钥文件（agent_*_key.txt）" -ForegroundColor Yellow
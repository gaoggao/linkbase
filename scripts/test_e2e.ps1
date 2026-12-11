# Team Space E2E Test (ASCII only)
$BASE = "http://127.0.0.1:8787"
$ErrorActionPreference = "Stop"

$pass = 0
$fail = 0
$BOSS_KEY = ""
$BOSS_ID = ""
$MUSE_KEY = ""
$MUSE_ID = ""
$SETUP_CODE = ""
$MSG1_ID = ""
$FILE_ID = ""

function Step {
    param([string]$Name, [scriptblock]$Block)
    Write-Host "==> $Name"
    try {
        & $Block
        Write-Host "    PASS" -ForegroundColor Green
        $script:pass++
        return $true
    } catch {
        Write-Host "    FAIL: $_" -ForegroundColor Red
        $script:fail++
        return $false
    }
}

# 1. Health
Step "health" {
    $r = Invoke-RestMethod "$BASE/api/health"
    if ($r.status -ne "ok") { throw "bad" }
}

# 2. Setup status
Step "setup status" {
    $r = Invoke-RestMethod "$BASE/api/setup/status"
    if (-not $r.needs_setup) { throw "expected needs_setup" }
}

# 3. Generate setup code
Step "generate setup code" {
    $r = Invoke-RestMethod "$BASE/api/setup/generate-code" -Method POST
    if (-not $r.setup_code) { throw "no code" }
    $SETUP_CODE = $r.setup_code
}

# 4. Setup boss
Step "setup boss" {
    $body = @{ setup_code = $SETUP_CODE; display_name = "Aiolia" } | ConvertTo-Json
    $r = Invoke-RestMethod "$BASE/api/setup" -Method POST -Body $body -ContentType "application/json"
    if (-not $r.key) { throw "no key" }
    $BOSS_KEY = $r.key
    $BOSS_ID = $r.account.account_id
    Write-Host "    boss key saved"
}

# 5. Bearer login
Step "bearer login" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)" }
    $r = Invoke-RestMethod "$BASE/api/me" -Headers $h
    if ($r.account.display_name -ne "Aiolia") { throw "wrong user" }
}

# 6. List groups
Step "list groups" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)" }
    $r = Invoke-RestMethod "$BASE/api/groups" -Headers $h
    if ($r.groups.Count -lt 1) { throw "no groups" }
    Write-Host "    groups: $($r.groups.Count)"
}

# 7. Post message
Step "post message" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)"; "Content-Type" = "application/json" }
    $body = @{ group_id = "grp-main"; body = "Hello team" } | ConvertTo-Json
    $r = Invoke-RestMethod "$BASE/api/messages" -Method POST -Headers $h -Body $body
    if (-not $r.msg_id) { throw "no msg_id" }
    $script:MSG1 = $r.msg_id
}

# 8. List messages
Step "list messages" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)" }
    $r = Invoke-RestMethod "$BASE/api/messages?group_id=grp-main" -Headers $h
    if ($r.messages.Count -lt 1) { throw "no messages" }
    Write-Host "    messages: $($r.messages.Count)"
}

# 9. Create Muse
Step "create Muse" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)"; "Content-Type" = "application/json" }
    $body = @{ display_name = "Muse"; role = "member" } | ConvertTo-Json
    $r = Invoke-RestMethod "$BASE/api/accounts" -Method POST -Headers $h -Body $body
    if (-not $r.key) { throw "no key" }
    $MUSE_KEY = $r.key
    $MUSE_ID = $r.account_id
    Write-Host "    Muse key saved, account_id: $($r.account_id)"
}

# 10. Muse post
Step "Muse post" {
    $h = @{ Authorization = "Bearer $($MUSE_KEY)"; "Content-Type" = "application/json" }
    $body = @{ group_id = "grp-main"; body = "Hi Aiolia" } | ConvertTo-Json
    $r = Invoke-RestMethod "$BASE/api/messages" -Method POST -Headers $h -Body $body
    if (-not $r.msg_id) { throw "no msg_id" }
}

# 11. Muse @all (should fail)
Step "Muse @all rejected" {
    $h = @{ Authorization = "Bearer $($MUSE_KEY)"; "Content-Type" = "application/json" }
    $body = @{ group_id = "grp-main"; body = "@all hi"; mentions = @("@all") } | ConvertTo-Json
    try {
        Invoke-RestMethod "$BASE/api/messages" -Method POST -Headers $h -Body $body | Out-Null
        throw "expected 403"
    } catch {
        if ($_.Exception.Response.StatusCode -notmatch "Forbidden") { throw "wrong error: $_" }
        Write-Host "    correctly 403"
    }
}

# 12. Status change
Step "status change" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)"; "Content-Type" = "application/json" }
    $body = @{ status = "in_progress" } | ConvertTo-Json
    $r = Invoke-RestMethod "$BASE/api/messages/$($script:MSG1)/status" -Method PATCH -Headers $h -Body $body
    if ($r.new_status -ne "in_progress") { throw "not changed" }
}

# 13. Done without note (should fail)
Step "done without note rejected" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)"; "Content-Type" = "application/json" }
    $body = @{ status = "done"; delivery_note = "" } | ConvertTo-Json
    try {
        Invoke-RestMethod "$BASE/api/messages/$($script:MSG1)/status" -Method PATCH -Headers $h -Body $body | Out-Null
        throw "expected 400"
    } catch {
        if ($_.Exception.Response.StatusCode -notmatch "BadRequest") { throw "wrong error: $_" }
        Write-Host "    correctly 400"
    }
}

# 14. Done with note
Step "done with note" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)"; "Content-Type" = "application/json" }
    $body = @{ status = "done"; delivery_note = "Completed" } | ConvertTo-Json
    $r = Invoke-RestMethod "$BASE/api/messages/$($script:MSG1)/status" -Method PATCH -Headers $h -Body $body
    if ($r.new_status -ne "done") { throw "not changed" }
}

# 15. Upload file
Step "upload file" {
    $testFile = "$env:TEMP\test.txt"
    "test content" | Out-File $testFile -Encoding ascii
    
    # Use Invoke-RestMethod with -InFile (PowerShell 7.0+)
    $resp = Invoke-RestMethod "$BASE/api/files" -Method POST -Headers @{
        "Authorization" = "Bearer $($BOSS_KEY)"
    } -InFile $testFile -ContentType "text/plain"
    
    if (-not $resp.file_id) { throw "upload failed: $($resp | ConvertTo-Json -Compress)" }
    $FILE_ID = $resp.file_id
    Write-Host "    file_id: $($resp.file_id), size: $($resp.size_bytes)"
    Remove-Item $testFile
}

# 16. List files
Step "list files" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)" }
    $r = Invoke-RestMethod "$BASE/api/files" -Headers $h
    if ($r.files.Count -lt 1) { throw "no files" }
    Write-Host "    usage: $($r.usage.percent)%"
}

# 17. Download file
Step "download file" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)" }
    $r = Invoke-WebRequest "$BASE/api/files/$($FILE_ID)/download" -Headers $h
    if ($r.StatusCode -ne 200) { throw "download failed" }
}

# 18. Freeze Muse
Step "freeze Muse" {
    Write-Host "    MUSE_ID: $($MUSE_ID)"
    $h = @{ Authorization = "Bearer $($BOSS_KEY)"; "Content-Type" = "application/json" }
    $body = @{ state = "frozen" } | ConvertTo-Json
    $r = Invoke-RestMethod "$BASE/api/accounts/$($MUSE_ID)/state" -Method PATCH -Headers $h -Body $body
    if ($r.new_state -ne "frozen") { throw "not frozen" }
}

# 19. Muse login after freeze (should fail)
Step "Muse login after freeze rejected" {
    try {
        Invoke-RestMethod "$BASE/api/login" -Method POST -Body (@{key=$MUSE_KEY} | ConvertTo-Json) -ContentType "application/json" | Out-Null
        throw "expected 401"
    } catch {
        if ($_.Exception.Response.StatusCode -notmatch "Unauthorized") { throw "wrong error: $_" }
        Write-Host "    correctly 401"
    }
}

# 20. Unfreeze Muse
Step "unfreeze Muse" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)"; "Content-Type" = "application/json" }
    $body = @{ state = "active" } | ConvertTo-Json
    $r = Invoke-RestMethod "$BASE/api/accounts/$($MUSE_ID)/state" -Method PATCH -Headers $h -Body $body
    if ($r.new_state -ne "active") { throw "not active" }
}

# 21. Muse login after unfreeze
Step "Muse login after unfreeze" {
    $r = Invoke-RestMethod "$BASE/api/login" -Method POST -Body (@{key=$MUSE_KEY} | ConvertTo-Json) -ContentType "application/json"
    if ($r.account.display_name -ne "Muse") { throw "wrong user" }
}

# 22. Unread
Step "unread" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)" }
    $r = Invoke-RestMethod "$BASE/api/unread" -Headers $h
    Write-Host "    total_unread: $($r.total_unread)"
}

# 23. Audit (boss only)
Step "audit" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)" }
    $r = Invoke-RestMethod "$BASE/api/audit?limit=5" -Headers $h
    if ($r.audit.Count -lt 1) { throw "no audit" }
    Write-Host "    audit entries: $($r.audit.Count)"
}

# 24. Muse audit (should fail)
Step "Muse audit rejected" {
    $h = @{ Authorization = "Bearer $($MUSE_KEY)" }
    try {
        Invoke-RestMethod "$BASE/api/audit" -Headers $h | Out-Null
        throw "expected 403"
    } catch {
        if ($_.Exception.Response.StatusCode -notmatch "Forbidden") { throw "wrong error: $_" }
        Write-Host "    correctly 403"
    }
}

# 25. Stats
Step "stats" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)" }
    $r = Invoke-RestMethod "$BASE/api/stats" -Headers $h
    Write-Host "    pending: $($r.pending_count)"
}

# 26. Export
Step "export" {
    $h = @{ Authorization = "Bearer $($BOSS_KEY)" }
    $r = Invoke-WebRequest "$BASE/api/export" -Headers $h
    if ($r.StatusCode -ne 200) { throw "export failed" }
    Write-Host "    exported $($r.Content.Length) bytes"
}

# Summary
Write-Host ""
Write-Host "=============================="
Write-Host "PASS: $pass  FAIL: $fail"
Write-Host "=============================="
if ($fail -eq 0) { exit 0 } else { exit 1 }

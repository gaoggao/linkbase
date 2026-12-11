# Team Space E2E Test (Simple version, no function scope issues)
$BASE = "http://127.0.0.1:8787"
$ErrorActionPreference = "Stop"

Write-Host "==> health"
$r = Invoke-RestMethod "$BASE/api/health"
if ($r.status -ne "ok") { throw "health check failed" }

Write-Host "==> setup status"
$r = Invoke-RestMethod "$BASE/api/setup/status"
if (-not $r.needs_setup) { throw "expected needs_setup=true" }

Write-Host "==> generate setup code"
$r = Invoke-RestMethod "$BASE/api/setup/generate-code" -Method POST
$setupCode = $r.setup_code
if (-not $setupCode) { throw "no setup code" }
Write-Host "    setup_code: $setupCode"

Write-Host "==> setup boss"
$body = @{ setup_code = $setupCode; display_name = "Aiolia" } | ConvertTo-Json
$r = Invoke-RestMethod "$BASE/api/setup" -Method POST -Body $body -ContentType "application/json"
$bossKey = $r.key
$bossId = $r.account.account_id
if (-not $bossKey) { throw "no key" }
Write-Host "    boss_id: $bossId"

Write-Host "==> bearer login"
$h = @{ Authorization = "Bearer $bossKey" }
$r = Invoke-RestMethod "$BASE/api/me" -Headers $h
if ($r.account.display_name -ne "Aiolia") { throw "wrong account" }

Write-Host "==> post message"
$body = @{ group_id = "grp-main"; body = "Hello team" } | ConvertTo-Json
$r = Invoke-RestMethod "$BASE/api/messages" -Method POST -Headers $h -Body $body
$msg1Id = $r.msg_id
if (-not $msg1Id) { throw "no msg_id" }
Write-Host "    msg_id: $msg1Id"

Write-Host "==> create Muse"
$body = @{ display_name = "Muse"; role = "member" } | ConvertTo-Json
$r = Invoke-RestMethod "$BASE/api/accounts" -Method POST -Headers $h -Body $body
$museKey = $r.key
$museId = $r.account_id
if (-not $museKey) { throw "no key" }
Write-Host "    muse_id: $museId"

Write-Host "==> Muse post"
$museH = @{ Authorization = "Bearer $museKey"; "Content-Type" = "application/json" }
$body = @{ group_id = "grp-main"; body = "Hi Aiolia" } | ConvertTo-Json
$r = Invoke-RestMethod "$BASE/api/messages" -Method POST -Headers $museH -Body $body
if (-not $r.msg_id) { throw "no msg_id" }

Write-Host "==> Muse @all rejected"
$body = @{ group_id = "grp-main"; body = "@all hi"; mentions = @("@all") } | ConvertTo-Json
try {
    Invoke-RestMethod "$BASE/api/messages" -Method POST -Headers $museH -Body $body | Out-Null
    throw "expected 403"
} catch {
    if ($_.Exception.Response.StatusCode -notmatch "Forbidden") { throw "wrong error" }
    Write-Host "    correctly 403"
}

Write-Host "==> status change"
$body = @{ status = "in_progress" } | ConvertTo-Json
$r = Invoke-RestMethod "$BASE/api/messages/$msg1Id/status" -Method PATCH -Headers $h -Body $body
if ($r.new_status -ne "in_progress") { throw "not changed" }

Write-Host "==> done without note rejected"
$body = @{ status = "done"; delivery_note = "" } | ConvertTo-Json
try {
    Invoke-RestMethod "$BASE/api/messages/$msg1Id/status" -Method PATCH -Headers $h -Body $body | Out-Null
    throw "expected 400"
} catch {
    if ($_.Exception.Response.StatusCode -notmatch "BadRequest") { throw "wrong error" }
    Write-Host "    correctly 400"
}

Write-Host "==> done with note"
$body = @{ status = "done"; delivery_note = "Completed" } | ConvertTo-Json
$r = Invoke-RestMethod "$BASE/api/messages/$msg1Id/status" -Method PATCH -Headers $h -Body $body
if ($r.new_status -ne "done") { throw "not changed" }

Write-Host "==> upload file"
$testFile = "$env:TEMP\test.txt"
"test content" | Out-File $testFile -Encoding ascii
# Use Start-Process to call curl.exe with proper argument passing
$curlArgs = @("-X", "POST", "$BASE/api/files", "-H", "Authorization: Bearer $bossKey", "-F", "file=@$testFile", "-s")
$curlResult = & curl.exe @curlArgs
$r = $curlResult | ConvertFrom-Json
$fileId = $r.file_id
if (-not $fileId) { throw "no file_id: $curlResult" }
Write-Host "    file_id: $fileId, size: $($r.size_bytes)"
Remove-Item $testFile

Write-Host "==> list files"
$r = Invoke-RestMethod "$BASE/api/files" -Headers $h
if ($r.files.Count -lt 1) { throw "no files" }
Write-Host "    files: $($r.files.Count), usage: $($r.usage.percent)%"

Write-Host "==> download file"
$r = Invoke-WebRequest "$BASE/api/files/$fileId/download" -Headers $h
if ($r.StatusCode -ne 200) { throw "download failed" }
Write-Host "    downloaded $($r.Content.Length) bytes"

Write-Host "==> freeze Muse"
$body = @{ state = "frozen" } | ConvertTo-Json
$r = Invoke-RestMethod "$BASE/api/accounts/$museId/state" -Method PATCH -Headers $h -Body $body
if ($r.new_state -ne "frozen") { throw "not frozen" }

Write-Host "==> Muse login after freeze rejected"
try {
    Invoke-RestMethod "$BASE/api/login" -Method POST -Body (@{key=$museKey} | ConvertTo-Json) -ContentType "application/json" | Out-Null
    throw "expected 401"
} catch {
    if ($_.Exception.Response.StatusCode -notmatch "Unauthorized") { throw "wrong error" }
    Write-Host "    correctly 401"
}

Write-Host "==> unfreeze Muse"
$body = @{ state = "active" } | ConvertTo-Json
$r = Invoke-RestMethod "$BASE/api/accounts/$museId/state" -Method PATCH -Headers $h -Body $body
if ($r.new_state -ne "active") { throw "not active" }

Write-Host "==> Muse login after unfreeze"
$r = Invoke-RestMethod "$BASE/api/login" -Method POST -Body (@{key=$museKey} | ConvertTo-Json) -ContentType "application/json"
if ($r.account.display_name -ne "Muse") { throw "wrong account" }

Write-Host "==> unread"
$r = Invoke-RestMethod "$BASE/api/unread" -Headers $h
Write-Host "    total_unread: $($r.total_unread)"

Write-Host "==> audit"
$r = Invoke-RestMethod "$BASE/api/audit?limit=5" -Headers $h
if ($r.audit.Count -lt 1) { throw "no audit" }
Write-Host "    audit entries: $($r.audit.Count)"

Write-Host "==> Muse audit rejected"
try {
    Invoke-RestMethod "$BASE/api/audit" -Headers $museH | Out-Null
    throw "expected 403"
} catch {
    if ($_.Exception.Response.StatusCode -notmatch "Forbidden") { throw "wrong error" }
    Write-Host "    correctly 403"
}

Write-Host "==> stats"
$r = Invoke-RestMethod "$BASE/api/stats" -Headers $h
Write-Host "    pending: $($r.pending_count)"

Write-Host "==> export"
$r = Invoke-WebRequest "$BASE/api/export" -Headers $h
if ($r.StatusCode -ne 200) { throw "export failed" }
Write-Host "    exported $($r.Content.Length) bytes"

Write-Host ""
Write-Host "=============================="
Write-Host "ALL TESTS PASSED"
Write-Host "=============================="
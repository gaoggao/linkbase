# 完整文件上传测试（用真 key）
$BASE = "http://127.0.0.1:8787"

# 1. 初始化（空库）
$setupResp = Invoke-RestMethod "$BASE/api/setup/generate-code" -Method POST
$setupCode = $setupResp.setup_code
Write-Host "Setup code: $setupCode"

$initResp = Invoke-RestMethod "$BASE/api/setup" -Method POST -Body (@{setup_code=$setupCode; display_name="TestBoss"} | ConvertTo-Json) -ContentType "application/json"
$bossKey = $initResp.key
Write-Host "Boss key: $bossKey"

# 2. 上传文件
$testFile = "$env:TEMP\test-upload.txt"
"This is a test file for upload." | Out-File $testFile -Encoding ascii

Add-Type -AssemblyName System.Net.Http
$client = New-Object System.Net.Http.HttpClient
$client.DefaultRequestHeaders.Add("Authorization", "Bearer $bossKey")

$form = New-Object System.Net.Http.MultipartFormDataContent
$fileStream = [System.IO.File]::OpenRead($testFile)
$fileContent = New-Object System.Net.Http.StreamContent ($fileStream)
$fileContent.Headers.ContentType = [System.Net.Http.Headers.MediaTypeHeaderValue]::Parse("text/plain")
$form.Add($fileContent, "file", "test-upload.txt")

$resp = $client.PostAsync("$BASE/api/files", $form).Result
$respBody = $resp.Content.ReadAsStringAsync().Result

Write-Host "`nUpload Status: $($resp.StatusCode)"
Write-Host "Upload Body: $respBody"

if ($resp.IsSuccessStatusCode) {
    $json = $respBody | ConvertFrom-Json
    Write-Host "`nFile ID: $($json.file_id)"
    Write-Host "Size: $($json.size_bytes) bytes"
    Write-Host "Download URL: $($json.download_url)"
    
    # 3. 下载文件
    $dlResp = $client.GetAsync("$BASE$($json.download_url)").Result
    Write-Host "`nDownload Status: $($dlResp.StatusCode)"
    Write-Host "Download Size: $($dlResp.Content.ReadAsByteArrayAsync().Result.Length) bytes"
}

$fileStream.Close()
Remove-Item $testFile
$client.Dispose()
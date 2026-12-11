# 临时测试文件上传
$BASE = "http://127.0.0.1:8787"
$testFile = "$env:TEMP\test.txt"
"test content" | Out-File $testFile -Encoding ascii

Add-Type -AssemblyName System.Net.Http
$client = New-Object System.Net.Http.HttpClient
# 用假 key 测试（应该返回 401，但能看出 multipart 格式是否正确）
$client.DefaultRequestHeaders.Add("Authorization", "Bearer tk_fake_key_for_testing")

$form = New-Object System.Net.Http.MultipartFormDataContent
$fileStream = [System.IO.File]::OpenRead($testFile)
$fileContent = New-Object System.Net.Http.StreamContent ($fileStream)
$fileContent.Headers.ContentType = [System.Net.Http.Headers.MediaTypeHeaderValue]::Parse("text/plain")
$form.Add($fileContent, "file", "test.txt")

$resp = $client.PostAsync("$BASE/api/files", $form).Result
$respBody = $resp.Content.ReadAsStringAsync().Result

Write-Host "Status: $($resp.StatusCode)"
Write-Host "Body: $respBody"

$fileStream.Close()
Remove-Item $testFile
$client.Dispose()
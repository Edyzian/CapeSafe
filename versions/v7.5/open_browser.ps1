# CapeSafe 浏览器打开器（仅参考 v6.8 的打开方式：PowerShell Start-Process <url> 打开默认浏览器）
# 由 启动.bat 在后台启动：等待 browser_url.txt 出现且服务健康后，用系统默认浏览器（本机为 Edge）普通窗口打开。
$ErrorActionPreference = 'SilentlyContinue'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$urlFile = Join-Path $root 'browser_url.txt'
$deadline = (Get-Date).AddSeconds(60)

$url = $null
while ((Get-Date) -lt $deadline) {
    if (Test-Path -LiteralPath $urlFile) {
        $text = [System.IO.File]::ReadAllText($urlFile, [System.Text.Encoding]::UTF8).Trim()
        if ($text -match '^http://127\.0\.0\.1:\d+/$') {
            $url = $text
            break
        }
    }
    Start-Sleep -Milliseconds 250
}
if (-not $url) { exit 0 }

$healthy = $false
while ((Get-Date) -lt $deadline) {
    try {
        $resp = Invoke-WebRequest -Uri ($url + '_stcore/health') -UseBasicParsing -TimeoutSec 2
        if ($resp.StatusCode -eq 200) {
            $healthy = $true
            break
        }
    } catch { }
    Start-Sleep -Milliseconds 350
}
if (-not $healthy) { exit 0 }

# 与 v6.8 相同：交给默认浏览器普通窗口打开，不使用自定义配置或 app 模式
Start-Process $url
exit 0

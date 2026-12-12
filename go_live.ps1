# TaskMaster - put your real site online from this PC
# ------------------------------------------------------
# Double-click go_live.bat (or run:  powershell -ExecutionPolicy Bypass -File go_live.ps1)
#
# Runs TaskMaster with your real database (db.sqlite3), debug pages off, and opens a
# public https link to it with Cloudflare Tunnel (the link stays the same while it runs).
# If that can't connect it tries localhost.run instead.
# If the link changes or the connection drops, the new link is shown and copied.
# Keep this window open while people use it. Press Ctrl+C to stop.

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$Host.UI.RawUI.WindowTitle = "TaskMaster - online"

$Port        = 8800
$Python      = Join-Path $PSScriptRoot "venv\Scripts\python.exe"
$Live        = Join-Path $PSScriptRoot "live"
$SecretFile  = Join-Path $PSScriptRoot ".secret_key"
$LinkFile    = Join-Path $Live "current_link.txt"
$ServerLog   = Join-Path $Live "server.log"
$ServerErr   = Join-Path $Live "server_errors.log"
$TunnelOut   = Join-Path $Live "tunnel.log"
$TunnelErr   = Join-Path $Live "tunnel_errors.log"
$KnownHosts  = Join-Path $Live "known_hosts"
$Ssh         = Join-Path $env:WINDIR "System32\OpenSSH\ssh.exe"
$Cloudflared = Join-Path $Live "cloudflared.exe"
$CloudflaredUrl = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"

function Say($text, $color = "Gray") { Write-Host $text -ForegroundColor $color }
function Stop-WithMessage($text) { Say ""; Say $text "Red"; Say ""; Read-Host "Press Enter to close"; exit 1 }

# Read a log file that another program is still writing to.
function Read-Shared($path) {
    if (-not (Test-Path -LiteralPath $path)) { return "" }
    try {
        $fs = [IO.File]::Open($path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
        $sr = New-Object IO.StreamReader($fs)
        $text = $sr.ReadToEnd(); $sr.Close(); return $text
    } catch { return "" }
}

function Show-Link($link, $isNew) {
    Set-Content -LiteralPath $LinkFile -Value $link -Encoding ASCII
    try { Set-Clipboard -Value $link } catch { }
    Say ""
    Say "  ==============================================================" "DarkYellow"
    if ($isNew) { Say "   The link CHANGED. Send this new one (already copied):" "Yellow" }
    else        { Say "   TaskMaster is online. Share this link (already copied):" "Green" }
    Say ""
    Say "     $link" "White"
    Say ""
    Say "   Admin:  $link/admin/" "Gray"
    Say "   Keep this window open. Ctrl+C stops it." "Gray"
    Say "  ==============================================================" "DarkYellow"
    Say ""
}

# ---- Tunnel providers ----
$LhrPattern = "https://[a-z0-9.-]+\.lhr\.life"
$CfPattern  = "https://[a-z0-9-]+\.trycloudflare\.com"

function Start-Tunnel($provider) {
    foreach ($f in @($TunnelOut, $TunnelErr)) { if (Test-Path -LiteralPath $f) { Remove-Item -LiteralPath $f -Force } }
    if ($provider -eq "cloudflare") {
        $cfArgs = "tunnel --url http://127.0.0.1:$Port --no-autoupdate --protocol http2 --logfile `"$TunnelOut`""
        return Start-Process -FilePath $Cloudflared -ArgumentList $cfArgs -WindowStyle Hidden -PassThru `
            -RedirectStandardError $TunnelErr
    }
    $sshArgs = "-T -o StrictHostKeyChecking=accept-new -o `"UserKnownHostsFile=$KnownHosts`" " +
               "-o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes " +
               "-R 80:127.0.0.1:$Port nokey@localhost.run"
    return Start-Process -FilePath $Ssh -ArgumentList $sshArgs -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $TunnelOut -RedirectStandardError $TunnelErr
}

function Get-Link($provider) {
    $text = (Read-Shared $TunnelOut) + "`n" + (Read-Shared $TunnelErr)
    if ($provider -eq "cloudflare") {
        if ($text -notmatch "Registered tunnel connection") { return $null }   # not reachable yet
        $pattern = $CfPattern
    } else { $pattern = $LhrPattern }
    $found = [regex]::Matches($text, $pattern)
    if ($found.Count -eq 0) { return $null }
    return $found[$found.Count - 1].Value      # the newest link (localhost.run rotates it now and then)
}

function Wait-Link($provider, $proc, $seconds) {
    for ($i = 0; $i -lt ($seconds * 2); $i++) {
        Start-Sleep -Milliseconds 500
        $link = Get-Link $provider
        if ($link) { return $link }
        if ($proc.HasExited) { return $null }
    }
    return $null
}

# TaskMaster itself, told which public address it is reached at (for links in reminder emails).
function Start-Site($link) {
    $env:SITE_URL = $link
    $proc = Start-Process -FilePath $Python -ArgumentList "manage.py runserver 127.0.0.1:$Port --insecure --noreload" `
        -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $ServerLog -RedirectStandardError $ServerErr
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 500
        try { Invoke-WebRequest -Uri "http://127.0.0.1:$Port/" -UseBasicParsing -TimeoutSec 3 | Out-Null; return $proc } catch { }
        if ($proc.HasExited) { break }
    }
    Stop-WithMessage "TaskMaster didn't start. See live\server_errors.log."
}

function Stop-Proc($proc) {
    if ($proc -and -not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
}

Say ""
Say "  TaskMaster - going online" "DarkYellow"
Say "  -------------------------" "DarkYellow"

if (-not (Test-Path -LiteralPath $Python)) { Stop-WithMessage "Couldn't find $Python. Run this from the TaskMaster folder (the one with manage.py and venv)." }
New-Item -ItemType Directory -Force -Path $Live | Out-Null

# ---- Settings for a public site (your normal `runserver` keeps its development settings) ----
if (-not (Test-Path -LiteralPath $SecretFile)) {
    & $Python -c "import secrets; print(secrets.token_urlsafe(64))" | Set-Content -LiteralPath $SecretFile -Encoding ASCII
}
$env:DJANGO_SECRET_KEY = (Get-Content -LiteralPath $SecretFile -Raw).Trim()
$env:DJANGO_DEBUG = "0"
$env:DJANGO_ALLOWED_HOSTS = ".lhr.life,.localhost.run,.trycloudflare.com,localhost,127.0.0.1"
$env:DJANGO_CSRF_TRUSTED_ORIGINS = "https://*.lhr.life,https://*.localhost.run,https://*.trycloudflare.com"
$env:DJANGO_BEHIND_PROXY = "1"
$env:DJANGO_SSL_REDIRECT = "0"          # the public link is already https
$env:TASKMASTER_REMINDERS_AUTORUN = "1"  # send due reminders while it runs
$env:PYTHONIOENCODING = "utf-8"

Say "`n[1/2] Preparing the database..." "Cyan"
& $Python manage.py migrate --noinput | Out-Null
if ($LASTEXITCODE -ne 0) { Stop-WithMessage "The database couldn't be prepared (see the error above)." }
Say "      OK (db.sqlite3)" "Green"

Say "`n[2/2] Opening the public link..." "Cyan"
$server = $null; $tunnel = $null
try {
    # 1st choice: Cloudflare Tunnel. Its link stays the same for as long as this window runs.
    if (-not (Test-Path -LiteralPath $Cloudflared)) {
        Say "      Cloudflare's tunnel program (cloudflared.exe, about 60 MB) is needed, from" "Gray"
        Say "      $CloudflaredUrl" "Gray"
        $answer = Read-Host "      Download it now? (y/n)"
        if ($answer -match '^(y|yes)$') {
            [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
            try {
                $ProgressPreference = "SilentlyContinue"
                Invoke-WebRequest -Uri $CloudflaredUrl -OutFile "$Cloudflared.download" -UseBasicParsing
                $sig = Get-AuthenticodeSignature -FilePath "$Cloudflared.download"
                if ($sig.Status -eq "Valid" -and $sig.SignerCertificate.Subject -match "Cloudflare") {
                    Move-Item "$Cloudflared.download" $Cloudflared -Force
                } else {
                    Remove-Item "$Cloudflared.download" -Force
                    Say "      The download isn't signed by Cloudflare, so it was deleted for safety." "Yellow"
                }
            } catch { Say "      Download failed: $($_.Exception.Message)" "Yellow" }
        }
    }
    $link = $null
    if (Test-Path -LiteralPath $Cloudflared) {
        $provider = "cloudflare"
        Say "      Connecting to Cloudflare..." "Gray"
        $tunnel = Start-Tunnel $provider
        $link = Wait-Link $provider $tunnel 60
        if (-not $link) { Stop-Proc $tunnel; Say "      Cloudflare didn't answer." "Yellow" }
    }

    # 2nd choice: localhost.run (no download, but its link changes now and then).
    if (-not $link -and (Test-Path -LiteralPath $Ssh)) {
        $provider = "localhost.run"
        Say "      Trying localhost.run instead..." "Gray"
        $tunnel = Start-Tunnel $provider
        $link = Wait-Link $provider $tunnel 30
        if (-not $link) { Stop-Proc $tunnel }
    }
    if (-not $link) {
        Stop-WithMessage ("No public link could be opened: your connection blocks both Cloudflare and localhost.run." +
            "`nTry again in a minute, or turn on a VPN on this PC (in 'full'/'global' mode) and start again.")
    }

    $server = Start-Site $link
    Show-Link $link $false

    # Keep it running: reconnect if the tunnel drops, and follow new links.
    while ($true) {
        Start-Sleep -Seconds 2
        if ($server.HasExited) { Stop-WithMessage "TaskMaster stopped unexpectedly. See live\server_errors.log." }
        if ($tunnel.HasExited) {
            Say "  Connection lost. Reconnecting..." "Yellow"
            Start-Sleep -Seconds 3
            $tunnel = Start-Tunnel $provider
            $new = Wait-Link $provider $tunnel 45
            if (-not $new) { continue }
        } else {
            $new = Get-Link $provider
        }
        if ($new -and $new -ne $link) {
            $link = $new
            Stop-Proc $server
            $server = Start-Site $link       # so reminder emails carry the new link
            Show-Link $link $true
        }
    }
} finally {
    Stop-Proc $tunnel
    Stop-Proc $server
    if (Test-Path -LiteralPath $LinkFile) { Remove-Item -LiteralPath $LinkFile -Force -ErrorAction SilentlyContinue }
    Say "`nStopped. The link no longer works." "Yellow"
}

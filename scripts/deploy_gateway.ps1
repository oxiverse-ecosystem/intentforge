param(
    [string]$ComposeFile = "services/docker-compose.dev.yml",
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"

function Wait-GatewayHealthy {
    param([string]$Container, [int]$Port, [int]$TimeoutSec = 60)
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $ok = docker exec $Container curl -fsS "http://127.0.0.1:$Port/health" 2>$null
        $code = $LASTEXITCODE
        $ErrorActionPreference = $prevPref
        if ($code -eq 0 -and $ok) {
            return $true
        }
        Start-Sleep -Seconds 1
    }
    throw "Timed out waiting for $Container on port $Port"
}

if (-not $SkipBuild) {
    Write-Host "[1/5] Building new gateway image while live gateway keeps serving..."
    docker compose -f $ComposeFile build gateway
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
    Write-Host "[1/5] Skipping build (-SkipBuild)."
}

Write-Host "[2/5] Starting standby green slot (:4011)..."
docker compose -f $ComposeFile --profile bluegreen up -d --no-build gateway-green
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[3/5] Waiting for green slot health..."
Wait-GatewayHealthy -Container "if-dev-gateway-green" -Port 4011 | Out-Null

Write-Host "[4/5] Recreating primary blue slot (:4010) while green serves traffic..."
docker compose -f $ComposeFile up -d --no-build gateway
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[5/5] Waiting for blue slot health, then stopping green..."
Wait-GatewayHealthy -Container "if-dev-gateway" -Port 4010 | Out-Null
docker compose -f $ComposeFile --profile bluegreen stop gateway-green | Out-Null

Write-Host "Zero-downtime gateway deploy complete."

param(
    [string]$BoundingBox = '79.78,6.85,80.02,7.05',
    [string]$OsrmImage = 'ghcr.io/project-osrm/osrm-backend:v26.7.3-debian'
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$dataDir = Join-Path $projectRoot 'maps/osrm'
New-Item -ItemType Directory -Path $dataDir -Force | Out-Null
$country = Join-Path $dataDir 'sri-lanka-latest.osm.pbf'
$region = Join-Path $dataDir 'colombo.osm.pbf'

if (-not (Get-Command osmium -ErrorAction SilentlyContinue)) {
    throw 'Install osmium-tool and add osmium to PATH before preparing OSRM.'
}
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Install Docker before preparing OSRM.'
}
if (-not (Test-Path -LiteralPath $country)) {
    Invoke-WebRequest -Uri 'https://download.geofabrik.de/asia/sri-lanka-latest.osm.pbf' -OutFile $country
}
& osmium extract --bbox $BoundingBox --strategy complete_ways --overwrite --output $region $country
if ($LASTEXITCODE -ne 0) { throw 'osmium extract failed' }

& docker run --rm -v "${dataDir}:/data" $OsrmImage osrm-extract --driving-side-index=on -p /opt/car.lua /data/colombo.osm.pbf
if ($LASTEXITCODE -ne 0) { throw 'osrm-extract failed' }
& docker run --rm -v "${dataDir}:/data" $OsrmImage osrm-partition /data/colombo.osrm
if ($LASTEXITCODE -ne 0) { throw 'osrm-partition failed' }
& docker run --rm -v "${dataDir}:/data" $OsrmImage osrm-customize /data/colombo.osrm
if ($LASTEXITCODE -ne 0) { throw 'osrm-customize failed' }
Write-Host 'Colombo OSRM graph is ready in maps/osrm.'

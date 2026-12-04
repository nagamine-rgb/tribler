# Adds two downloads whose paths contain spaces and brackets, asks the running Tribler to open their folders,
# and checks which Explorer windows actually opened.
param([string]$Root)
$ErrorActionPreference = "Continue"
$h = @{ "X-Api-Key" = "smoketest" }
$base = "http://localhost:8085/api"
$shell = New-Object -ComObject Shell.Application

function Explorer-Paths { @($shell.Windows() | ForEach-Object { try { $_.Document.Folder.Self.Path } catch {} }) }
function Close-Explorers { $shell.Windows() | ForEach-Object { try { $_.Quit() } catch {} }; Start-Sleep 1 }

$cases = @(
  @{ torrent = "show.torrent";   dest = $Root;                    expect = (Join-Path $Root "My Show [1080p]") },
  @{ torrent = "single.torrent"; dest = (Join-Path $Root "single files"); expect = (Join-Path $Root "single files") }
)
$failed = 0
foreach ($c in $cases) {
  Close-Explorers
  $uri = "file:///" + ((Join-Path $Root $c.torrent) -replace '\\', '/')
  $body = @{ uri = $uri; destination = $c.dest; anon_hops = 0 } | ConvertTo-Json
  $r = Invoke-RestMethod -Method Put -Uri "$base/downloads" -Headers $h -ContentType "application/json" -Body $body
  Start-Sleep 3
  $o = Invoke-RestMethod -Method Put -Uri "$base/downloads/$($r.infohash)/open_folder" -Headers $h
  Write-Host "open_folder($($c.torrent)) -> $($o | ConvertTo-Json -Compress)"
  $seen = @()
  for ($i = 0; $i -lt 10; $i++) { Start-Sleep 1; $seen = Explorer-Paths; if ($seen -contains $c.expect) { break } }
  Write-Host "  Explorer windows: $($seen -join ' | ')"
  if ($seen -contains $c.expect) { Write-Host "  OK: opened $($c.expect)" } else { Write-Host "  FAIL: expected $($c.expect)"; $failed++ }
}

# For comparison: the previous implementation (argument list -> whole "/select,..." argument gets quoted)
Close-Explorers
$file = Join-Path $Root "single files\my movie (2024).bin"
python -c "import subprocess,sys; subprocess.Popen(['explorer', '/select,' + sys.argv[1]])" "$file"
Start-Sleep 4
Write-Host "Previous implementation opened: $((Explorer-Paths) -join ' | ')"
Close-Explorers

if ($failed) { Write-Host "$failed open_folder case(s) failed"; exit 1 }
exit 0

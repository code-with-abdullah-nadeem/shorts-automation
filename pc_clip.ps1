# Hourly clipping on this PC (Task Scheduler: "Shorts - clip on PC"). GitHub does uploads + dashboard.
$root = Split-Path -Parent $PSScriptRoot          # C:\clipping
$data = Join-Path $root "cloud_data"
$env:CLOUD_STATE = "1"
$env:SHORTS_DATA = $data
$env:PYTHONUTF8 = "1"
function Import-KvEnv($root) {  # Upstash credentials from the dashboard's local settings
  Get-Content "$root\dashboard\.env.local" | Where-Object { $_ -match '^(KV_REST_API_URL|KV_REST_API_TOKEN)=' } | ForEach-Object {
    $k, $v = $_ -split '=', 2; Set-Item "env:$k" ($v.Trim('"'))
  }
}
Import-KvEnv $root

New-Item -ItemType Directory -Force "$data\youtube" | Out-Null
Copy-Item "$root\youtube\cookies.txt" "$data\youtube\cookies.txt" -Force   # spare-account cookies for downloads
# cmd does the redirect: plain UTF-8 log, and warnings on stderr aren't turned into PowerShell errors
cmd /c "python `"$PSScriptRoot\pc_clip.py`" >> `"$data\pc_clip.log`" 2>&1"

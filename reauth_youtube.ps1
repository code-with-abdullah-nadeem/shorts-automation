# Re-sign in to YouTube when the sign-in expires (uploads stop / GitHub emails a failed "Sync" run).
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File C:\clipping\auto\reauth_youtube.ps1
# 1) opens the browser to sign in, 2) copies the new sign-in to GitHub secrets and to the shared Upstash storage.
$ErrorActionPreference = "Stop"
$root = "C:\clipping"
Remove-Item "$root\youtube\token_agent.json" -ErrorAction SilentlyContinue
python "$root\auto\agent.py" --login

Get-Content "$root\youtube\token_agent.json" -Raw | & "C:\Program Files\GitHub CLI\gh.exe" secret set YT_TOKEN_JSON --repo code-with-abdullah-nadeem/shorts-automation

Get-Content "$root\dashboard\.env.local" | Where-Object { $_ -match '^(KV_REST_API_URL|KV_REST_API_TOKEN)=' } | ForEach-Object {
  $k, $v = $_ -split '=', 2; Set-Item "env:$k" ($v.Trim('"'))   # Upstash credentials
}
$env:SHORTS_DATA = "$root\cloud_data"
python "$root\auto\cloudstate.py" put youtube/token_agent.json "$root\youtube\token_agent.json"
Write-Host "Done. The next GitHub sync (within 15 min) uses the new sign-in."

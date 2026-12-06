# Read-only local mirror for HUNGER TrackedQuests.sav. No network access.
param([string]$Source)
$ErrorActionPreference = 'Stop'
if (-not $Source) {
    $default = Join-Path $env:LOCALAPPDATA 'Hunger\Saved\SaveGames\TrackedQuests.sav'
    if (Test-Path -LiteralPath $default -PathType Leaf) { $Source = $default }
    else { $Source = Read-Host 'Enter full path to TrackedQuests.sav' }
}
$Source = [IO.Path]::GetFullPath($Source.Trim('"'))
if ([IO.Path]::GetFileName($Source) -ne 'TrackedQuests.sav' -or -not (Test-Path -LiteralPath $Source -PathType Leaf)) { throw 'Select an existing TrackedQuests.sav file.' }
$folder = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'HungerSync'
$dest = Join-Path $folder 'TrackedQuests.sav'
if ([string]::Equals($Source,$dest,[StringComparison]::OrdinalIgnoreCase)) { throw 'Source must be the original game save, not the mirror.' }
New-Item -ItemType Directory -Path $folder -Force | Out-Null
Write-Host "Source (read only): $Source"
Write-Host "Select this folder on the website: $folder"
Write-Host 'Keep this window open. Ctrl+C stops synchronization.'
$last = ''
while ($true) {
    $tmp = $null
    try {
        $before = Get-Item -LiteralPath $Source
        if ($before.Length -lt 4 -or $before.Length -gt 8388608) { throw 'Invalid save size.' }
        $bytes = [IO.File]::ReadAllBytes($Source)
        $after = Get-Item -LiteralPath $Source
        if ($before.Length -ne $after.Length -or $before.LastWriteTimeUtc -ne $after.LastWriteTimeUtc -or $bytes.Length -ne $after.Length) { throw 'Save is being updated.' }
        if ([Text.Encoding]::ASCII.GetString($bytes,0,4) -ne 'GVAS') { throw 'Invalid GVAS header.' }
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $hash = [Convert]::ToBase64String($sha.ComputeHash($bytes)) } finally { $sha.Dispose() }
        if ($hash -ne $last -or -not (Test-Path -LiteralPath $dest -PathType Leaf)) {
            $tmp = Join-Path $folder ('.hunger-' + [Guid]::NewGuid().ToString('N') + '.tmp')
            [IO.File]::WriteAllBytes($tmp,$bytes)
            if (Test-Path -LiteralPath $dest) { [IO.File]::Replace($tmp,$dest,$null) } else { [IO.File]::Move($tmp,$dest) }
            $last = $hash
            Write-Host ((Get-Date -Format 'HH:mm:ss') + ' Save copied.')
        }
    } catch { Write-Warning $_.Exception.Message }
    finally { if ($tmp -and (Test-Path -LiteralPath $tmp)) { Remove-Item -LiteralPath $tmp -Force } }
    Start-Sleep -Seconds 3
}

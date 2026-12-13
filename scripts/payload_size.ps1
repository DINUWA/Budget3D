# Reserve one extra 4 KiB block per entry and 64 MiB for setup overhead.
param([Parameter(Mandatory)][string]$Zip, [Parameter(Mandatory)][string]$Archive, [string]$Overlay)
$ErrorActionPreference = 'Stop'
[long]$bytes = 64MB
$count = 0
& $Zip l -slt -ba $Archive | ForEach-Object {
    if ($_ -match '^Size = ([0-9]+)$') {
        $bytes += [long]$Matches[1] + 4KB
        $count++
    }
}
if ($LASTEXITCODE -or !$count) { throw 'Cannot determine archive space requirements.' }
if ($Overlay) {
    foreach ($entry in Get-ChildItem -LiteralPath $Overlay -Recurse -Force) {
        $bytes += 4KB
        if (!$entry.PSIsContainer) { $bytes += $entry.Length }
    }
}
[int][Math]::Ceiling($bytes / 1KB)

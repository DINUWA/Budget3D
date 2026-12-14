# Windows PowerShell 5.1 can silently miss deep Torch paths with Test-Path.
param([Parameter(Mandatory)][string]$Root, [switch]$Removed)
$ErrorActionPreference = 'Stop'
$list = Join-Path $PSScriptRoot 'files.txt'
$overlay = Join-Path $PSScriptRoot 'phase13_overlay.json'
if ((Get-FileHash -LiteralPath $list -Algorithm SHA256).Hash -ne
    'BCB54E4AF7B1BDC3D96569D6E0E73FAD2E260027ECCE3910D0824D406D56F5AA') {
    throw 'Wrong Phase 13 file list.'
}
if ((Get-FileHash -LiteralPath $overlay -Algorithm SHA256).Hash -ne
    'A2E16F93F369D30C7691D636918BC1DD86DB85C27DCCE86D4649AE04AC65B323') {
    throw 'Wrong Phase 13 overlay manifest.'
}
if (!('StudioFileAudit' -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.IO;
using System.Runtime.InteropServices;
public static class StudioFileAudit {
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true, ExactSpelling=true)]
    static extern uint GetFileAttributesW(string name);
    public static int Count(string root, string list) {
        string prefix = @"\\?\" + Path.GetFullPath(root).TrimEnd('\\') + @"\";
        int count = 0;
        foreach (string item in File.ReadLines(list, System.Text.Encoding.Unicode)) {
            uint attr = GetFileAttributesW(prefix + item);
            if (attr == UInt32.MaxValue) {
                int error = Marshal.GetLastWin32Error();
                if (error != 2 && error != 3) throw new IOException("Cannot inspect managed file");
            } else {
                if ((attr & 16) != 0) throw new IOException("Expected a file");
                count++;
            }
        }
        return count;
    }
}
"@
}
$present = [StudioFileAudit]::Count($Root, $list)
$changed = 0
if (!$Removed) {
    $expected = Get-Content -LiteralPath $overlay -Raw | ConvertFrom-Json
    foreach ($item in $expected.PSObject.Properties) {
        $path = Join-Path $Root $item.Name
        if (!(Test-Path -LiteralPath $path -PathType Leaf) -or
            (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $item.Value) {
            $changed++
        }
    }
}
[pscustomobject]@{
    managedFilesPresent = $present
    managedFilesExpected = if ($Removed) { 0 } else { 91677 }
    changedOverlayFiles = if ($Removed) { $null } else { $changed }
}

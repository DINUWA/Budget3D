# Build Setup and both adjacent offline payloads.
param([string]$Base = "$PSScriptRoot/../releases/phase2")
& "$PSScriptRoot/package_bin.ps1" -Base $Base

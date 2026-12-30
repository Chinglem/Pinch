#requires -Version 7.6
[CmdletBinding()]
param(
    [string]$VrcftDir = "${env:ProgramFiles(x86)}\Steam\steamapps\common\VRCFaceTracking",
    [string]$ModulePath = (Join-Path $PSScriptRoot 'modules\1.0.1\VRCFTPicoModule.dll'),
    [switch]$ResetConfig
)
$ErrorActionPreference = 'Stop'
if (-not $IsWindows -or -not [Environment]::Is64BitProcess) {
    throw 'Use PowerShell 7.6 or later on Windows x64.'
}

$runtimes = foreach ($line in (dotnet --list-runtimes)) {
    if ($line -match '^Microsoft\.NETCore\.App (10\.\d+\.\d+) \[(.+)\]$') {
        [pscustomobject]@{ Version = [version]$Matches[1]; Path = Join-Path $Matches[2] $Matches[1] }
    }
}
$runtime = $runtimes | Sort-Object Version -Descending | Select-Object -First 1
if (-not $runtime) { throw 'Install .NET 10 Runtime x64 first.' }

$libraries = @(
    'VRCFaceTracking.SDK.dll'
    'VRCFaceTracking.Core.dll'
    'Microsoft.Extensions.Logging.Abstractions.dll'
    'Microsoft.Extensions.DependencyInjection.Abstractions.dll'
    'CommunityToolkit.Mvvm.dll'
    'Newtonsoft.Json.dll'
    'Sentry.dll'
) | ForEach-Object { (Resolve-Path -LiteralPath (Join-Path $VrcftDir $_)).Path }
$module = Get-Item -LiteralPath $ModulePath
if ($module.Name -ne 'VRCFTPicoModule.dll') { throw 'ModulePath must point to VRCFTPicoModule.dll.' }

# PowerShell 7 ships Roslyn. Compile against the runtime used by the host.
$system = Get-ChildItem -LiteralPath $runtime.Path -Filter 'System.*.dll' -File |
    Where-Object { $_.Name -notlike '*.Native.dll' }
$refs = [Microsoft.CodeAnalysis.MetadataReference[]](($libraries + $system.FullName) |
    ForEach-Object { [Microsoft.CodeAnalysis.MetadataReference]::CreateFromFile($_) })
$trees = [Microsoft.CodeAnalysis.SyntaxTree[]]@(
    foreach ($file in 'SpaceBridge.cs','PicoHost.cs','VrcConnection.cs') {
        $source = [IO.File]::ReadAllText((Join-Path $PSScriptRoot $file))
        [Microsoft.CodeAnalysis.CSharp.CSharpSyntaxTree]::ParseText($source)
    }
)
$options = [Microsoft.CodeAnalysis.CSharp.CSharpCompilationOptions]::new([Microsoft.CodeAnalysis.OutputKind]::ConsoleApplication)
$compilation = [Microsoft.CodeAnalysis.CSharp.CSharpCompilation]::Create('PicoHost', $trees, $refs, $options)
$out = Join-Path $PSScriptRoot 'host'
New-Item -ItemType Directory -Path $out -Force | Out-Null
$stream = [IO.MemoryStream]::new()
try {
    $result = $compilation.Emit($stream)
    if (-not $result.Success) {
        throw ($result.Diagnostics -join [Environment]::NewLine)
    }
    [IO.File]::WriteAllBytes((Join-Path $out 'PicoHost.dll'), $stream.ToArray())
} finally {
    $stream.Dispose()
}

Copy-Item -LiteralPath $libraries -Destination $out -Force
Copy-Item -LiteralPath $module.FullName -Destination $out -Force
& (Join-Path $PSScriptRoot 'scripts/Initialize-HostConfig.ps1') -DefaultConfig (Join-Path $PSScriptRoot 'config.default.ini') -Config (Join-Path $out 'config.ini') -Reset:$ResetConfig
@{runtimeOptions=@{tfm='net10.0'; framework=@{name='Microsoft.NETCore.App'; version='10.0.0'}}} |
    ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $out 'PicoHost.runtimeconfig.json') -Encoding utf8NoBOM

# Bundle only the .NET host and selected shared runtime. End users do not need
# a machine-wide .NET installation. pico_solo.py stages this directory beside
# PicoHost.dll and prefers its dotnet.exe when starting the host.
$dotnetRoot = Split-Path (Split-Path (Split-Path $runtime.Path -Parent) -Parent) -Parent
$portableRuntime = Join-Path $out 'runtime'
if (Test-Path -LiteralPath $portableRuntime) {
    Remove-Item -LiteralPath $portableRuntime -Recurse -Force
}
New-Item -ItemType Directory -Path $portableRuntime -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $dotnetRoot 'dotnet.exe') -Destination $portableRuntime -Force
$portableFxr = Join-Path $portableRuntime "host/fxr/$($runtime.Version)"
New-Item -ItemType Directory -Path $portableFxr -Force | Out-Null
Get-ChildItem -LiteralPath (Join-Path $dotnetRoot "host/fxr/$($runtime.Version)") -Force |
    Copy-Item -Destination $portableFxr -Recurse -Force
$sharedTarget = Join-Path $portableRuntime "shared/Microsoft.NETCore.App/$($runtime.Version)"
New-Item -ItemType Directory -Path $sharedTarget -Force | Out-Null
Get-ChildItem -LiteralPath $runtime.Path -Force | Copy-Item -Destination $sharedTarget -Recurse -Force
foreach ($notice in 'LICENSE.txt','ThirdPartyNotices.txt') {
    $noticePath = Join-Path $dotnetRoot $notice
    if (Test-Path -LiteralPath $noticePath) {
        Copy-Item -LiteralPath $noticePath -Destination $portableRuntime -Force
    }
}
Write-Host "Built PicoHost in $out using .NET $($runtime.Version)"

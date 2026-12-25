# Exercise the build's config step without PICO or VRCFaceTracking binaries.
$ErrorActionPreference = 'Stop'
$initialize = Join-Path $PSScriptRoot 'scripts/Initialize-HostConfig.ps1'
$temp = [IO.Directory]::CreateTempSubdirectory('pinch-config-')
try {
    $source = Join-Path $temp.FullName 'config.default.ini'
    $config = Join-Path $temp.FullName 'config.ini'
    [IO.File]::WriteAllText($source, "jaw_open_gain: 1.0`n")
    & $initialize -DefaultConfig $source -Config $config
    if ((Get-FileHash $source).Hash -ne (Get-FileHash $config).Hash) {
        throw 'First build did not install the default config.'
    }

    [IO.File]::WriteAllText($config, "jaw_open_gain: 0.75`r`n# personal`r`n")
    $customHash = (Get-FileHash $config).Hash
    [IO.File]::WriteAllText($source, "jaw_open_gain: 1.2`n")
    & $initialize -DefaultConfig $source -Config $config
    if ((Get-FileHash $config).Hash -ne $customHash) {
        throw 'Rebuild overwrote the existing config.'
    }

    & $initialize -DefaultConfig $source -Config $config -Reset
    if ((Get-FileHash $source).Hash -ne (Get-FileHash $config).Hash) {
        throw 'Explicit reset did not install the current default.'
    }
    Write-Output 'Host config: initialization, preservation and reset passed.'
} finally {
    $temp.Delete($true)
}

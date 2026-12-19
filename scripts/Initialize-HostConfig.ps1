param(
    [Parameter(Mandatory)][string]$DefaultConfig,
    [Parameter(Mandatory)][string]$Config,
    [switch]$Reset
)

if ($Reset -or -not [IO.File]::Exists($Config)) {
    [IO.File]::Copy($DefaultConfig, $Config, $Reset.IsPresent)
}

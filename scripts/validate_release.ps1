param([Parameter(Mandatory=$true)][string]$Path,[Parameter(Mandatory=$true)][ValidateSet('top20','feedback')][string]$Kind)
$root=Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH=Join-Path $root '.deps'
& 'C:\Users\dell\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' (Join-Path $PSScriptRoot 'validate_release.py') --kind $Kind --input $Path
exit $LASTEXITCODE

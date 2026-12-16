[CmdletBinding()]
param(
    [switch]$Serve
)

$ErrorActionPreference = 'Stop'
$scriptDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$publishDirectory = Split-Path -Parent $scriptDirectory

if (-not (Get-Command mdbook -ErrorAction SilentlyContinue)) {
    throw '未找到 mdbook。请先执行：cargo install mdbook --version 0.5.1 --locked'
}

Push-Location $publishDirectory
try {
    if ($Serve) {
        mdbook serve --open
    }
    else {
        mdbook build
        Write-Host "构建完成：$(Join-Path $publishDirectory 'book')"
    }
}
finally {
    Pop-Location
}

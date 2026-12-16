[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$scriptDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$publishDirectory = Split-Path -Parent $scriptDirectory
$sourceDirectory = Join-Path $publishDirectory 'src'

$documents = @(
    '01-overview-data-plane.md',
    '02-cluster-control-plane.md',
    '03-switch-control-plane.md'
)

$failed = $false
foreach ($document in $documents) {
    $path = Join-Path $sourceDirectory $document
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        Write-Error "缺少文档：$path"
        $failed = $true
        continue
    }

    $content = [System.IO.File]::ReadAllText($path, [System.Text.Encoding]::UTF8)
    $lines = $content -split "`r?`n"
    $fences = @($lines | Where-Object { $_ -match '^```' }).Count
    $mermaid = @($lines | Where-Object { $_ -eq '```mermaid' }).Count
    $annotations = [regex]::Matches($content, '【[^】]*】').Count

    if ($fences % 2 -ne 0) {
        Write-Error "$document 的代码围栏不成对"
        $failed = $true
    }
    if ($annotations -ne 0) {
        Write-Error "$document 仍含 $annotations 处【】标注"
        $failed = $true
    }
    if ($content -notmatch '^# ' ) {
        Write-Error "$document 缺少一级标题"
        $failed = $true
    }

    Write-Host "$document：$($lines.Count) 行，$mermaid 张 Mermaid 图"
}

if ($failed) {
    exit 1
}

Write-Host 'Markdown 发布检查通过。'

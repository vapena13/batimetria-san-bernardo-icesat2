$ErrorActionPreference = 'Stop'
$proyectoSB = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
foreach ($categoriaSB in @('cobertura','perfiles','lidar','sdb_multifecha','sdb_despejado','sdb_cobertura')) {
    $destinoSB = Join-Path $PSScriptRoot "recursos/$categoriaSB"
    New-Item -ItemType Directory -Path $destinoSB -Force | Out-Null
    Get-ChildItem -LiteralPath (Join-Path $proyectoSB "resultados/$categoriaSB") -Filter '*.png' | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $destinoSB -Force
    }
}
foreach ($archivoSB in @('referencias.bib','estilo.css','typst-template.typ')) {
    Copy-Item -LiteralPath (Join-Path (Split-Path $PSScriptRoot -Parent) "compartido/$archivoSB") -Destination $PSScriptRoot -Force
}

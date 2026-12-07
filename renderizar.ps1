param([ValidateSet('radar','amep')][string]$Documento = 'radar')
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if ($Documento -eq 'radar') {
        & quarto render documentos/radar/informe.qmd --to elsevier-pdf
    } else {
        & quarto render documentos/amep/informe.qmd --to all
    }
    if ($LASTEXITCODE -ne 0) { throw 'Falló la compilación.' }
} finally { Pop-Location }

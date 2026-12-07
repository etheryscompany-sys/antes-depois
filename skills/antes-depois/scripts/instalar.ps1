# Instalador da skill antes-depois para Windows sem Python.
# Pode rodar quantas vezes quiser: o que ja estiver pronto e pulado.
# Instala, se faltar, o FFmpeg e o uv (via winget), o Python 3.12 e as bibliotecas, num ambiente proprio
# em ~/.antes-depois/venv (fora da pasta da skill, para sobreviver as atualizacoes dela).
$ErrorActionPreference = "Stop"
$scripts = Split-Path -Parent $MyInvocation.MyCommand.Path
$casa = Join-Path $HOME ".antes-depois"
New-Item -ItemType Directory -Force $casa | Out-Null

function Atualizar-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

function Garantir-Programa($comando, $idWinget, $nome) {
    if (Get-Command $comando -ErrorAction SilentlyContinue) { Write-Host "ok  $nome"; return }
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "$nome nao encontrado e o winget nao esta disponivel. Instale $nome e rode de novo."
    }
    Write-Host "... instalando $nome"
    winget install --id $idWinget -e --accept-package-agreements --accept-source-agreements --silent | Out-Null
    Atualizar-Path
    if (-not (Get-Command $comando -ErrorAction SilentlyContinue)) {
        throw "$nome foi instalado, mas o terminal ainda nao o enxerga. Feche e abra o terminal e rode de novo."
    }
    Write-Host "ok  $nome"
}

Garantir-Programa "ffmpeg" "Gyan.FFmpeg.Essentials" "FFmpeg"
Garantir-Programa "uv" "astral-sh.uv" "uv"

$py = Join-Path $casa "venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "... criando o ambiente Python (3.12)"
    uv venv --python 3.12 (Join-Path $casa "venv") | Out-Null
}
Write-Host "... conferindo as bibliotecas"
uv pip install --python $py -r (Join-Path $scripts "requirements.txt") | Out-Null

& $py (Join-Path $scripts "ad.py") diagnostico
if ($LASTEXITCODE -ne 0) { throw "As bibliotecas nao carregaram." }
Write-Host ""
Write-Host "Pronto. Abra o Claude Code na pasta das fotos da paciente e digite /antes-depois"

<#
.SYNOPSIS
    Instalador do Atticus para Windows.

.DESCRIPTION
    Copia os arquivos publicados para %LOCALAPPDATA%\Atticus\App,
    cria atalhos no Menu Iniciar e Area de Trabalho,
    e opcionalmente habilita inicialização automática com o Windows.

.NOTES
    Execute com PowerShell (nao precisa de Admin).
    Uso: .\Instalar.ps1 [-AutoStart] [-NoDesktopShortcut] [-NoStartMenuShortcut]
#>

param(
    [switch]$AutoStart,
    [switch]$NoDesktopShortcut,
    [switch]$NoStartMenuShortcut
)

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$srcDir = Join-Path $scriptDir "dist\Atticus"
$installDir = Join-Path $env:LOCALAPPDATA "Atticus\App"
$startMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Atticus"
$desktopDir = [Environment]::GetFolderPath("Desktop")

Write-Host "=== Atticus Windows Installer ===" -ForegroundColor Cyan
Write-Host "Origem:  $srcDir"
Write-Host "Destino: $installDir"
Write-Host ""

# Verificar se existe build
if (-not (Test-Path $srcDir)) {
    Write-Error "Build nao encontrado em $srcDir. Rode 'dotnet publish' primeiro."
    exit 1
}

# Criar diretório de instalação
Write-Host "Copiando arquivos..." -ForegroundColor Yellow
if (Test-Path $installDir) {
    Remove-Item $installDir -Recurse -Force -ErrorAction SilentlyContinue
}
New-Item -ItemType Directory -Path $installDir -Force | Out-Null
Copy-Item -Path (Join-Path $srcDir "*") -Destination $installDir -Recurse -Force

# Criar atalho no Menu Iniciar
if (-not $NoStartMenuShortcut) {
    Write-Host "Criando atalho no Menu Iniciar..." -ForegroundColor Yellow
    New-Item -ItemType Directory -Path $startMenuDir -Force | Out-Null
    $shortcutPath = Join-Path $startMenuDir "Atticus.lnk"
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = Join-Path $installDir "Atticus.exe"
    $shortcut.WorkingDirectory = $installDir
    $shortcut.IconLocation = Join-Path $installDir "ui\AppIcon.ico"
    $shortcut.Description = "Atticus - assistente local por voz e texto"
    $shortcut.Save()
}

# Criar atalho na Area de Trabalho
if (-not $NoDesktopShortcut) {
    Write-Host "Criando atalho na Area de Trabalho..." -ForegroundColor Yellow
    $shortcutPath = Join-Path $desktopDir "Atticus.lnk"
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = Join-Path $installDir "Atticus.exe"
    $shortcut.WorkingDirectory = $installDir
    $shortcut.IconLocation = Join-Path $installDir "ui\AppIcon.ico"
    $shortcut.Description = "Atticus - assistente local por voz e texto"
    $shortcut.Save()
}

# Configurar autostart (HKCU\Run)
if ($AutoStart) {
    Write-Host "Habilitando inicialização automática..." -ForegroundColor Yellow
    $runKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
    $exePath = Join-Path $installDir "Atticus.exe"
    Set-ItemProperty -Path $runKey -Name "Atticus" -Value "`"$exePath`"" -Force
    Write-Host "  Autostart ativado em $runKey"
} else {
    Write-Host "Autostart nao ativado (use -AutoStart para habilitar)." -ForegroundColor Gray
}

# Instalar Tesseract OCR (necessário para ler texto na tela e clicar em elementos)
Write-Host ""
Write-Host "Verificando o Tesseract OCR (para leitura de tela e clique em elementos)..." -ForegroundColor Yellow
$tesseractPath = Get-Command "tesseract" -ErrorAction SilentlyContinue
if (-not $tesseractPath) {
    Write-Host "Tesseract nao encontrado. Instalando via winget (pode pedir confirmacao)..." -ForegroundColor Yellow
    & winget install "UB-Mannheim.TesseractOCR" --scope user --accept-package-agreements --accept-source-agreements 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "Tesseract OCR instalado com sucesso." -ForegroundColor Green
    } else {
        Write-Host "Nao foi possivel instalar o Tesseract automaticamente. Instale manualmente em:" -ForegroundColor Yellow
        Write-Host "  https://github.com/UB-Mannheim/tesseract/wiki" -ForegroundColor Gray
        Write-Host "  (O Atticus funciona, mas nao consegue clicar em elementos por texto na tela sem o Tesseract.)" -ForegroundColor Gray
    }
} else {
    Write-Host "Tesseract OCR ja esta instalado." -ForegroundColor Green
}

Write-Host ""
Write-Host "=== Instalacao concluída ===" -ForegroundColor Green
Write-Host "Executável: $installDir\Atticus.exe"
Write-Host "Atalho global: Ctrl+Alt+Espaco"
Write-Host "Dados/Logs: $env:LOCALAPPDATA\Atticus\"
Write-Host ""
Write-Host "Para desinstalar, remova a pasta $installDir e os atalhos criados."
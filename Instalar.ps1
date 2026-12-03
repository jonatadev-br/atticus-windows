<#
.SYNOPSIS
    Instalador do Atticus para Windows.

.DESCRIPTION
    Copia os arquivos publicados para %LOCALAPPDATA%\Atticus\App,
    cria atalhos no Menu Iniciar e Área de Trabalho,
    e opcionalmente habilita inicialização automática com o Windows.

.NOTES
    Execute com PowerShell (não precisa de Admin).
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
    Write-Error "Build não encontrado em $srcDir. Rode 'dotnet publish' primeiro."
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
    $shortcut.Description = "Atticus — assistente local por voz e texto"
    $shortcut.Save()
}

# Criar atalho na Área de Trabalho
if (-not $NoDesktopShortcut) {
    Write-Host "Criando atalho na Área de Trabalho..." -ForegroundColor Yellow
    $shortcutPath = Join-Path $desktopDir "Atticus.lnk"
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = Join-Path $installDir "Atticus.exe"
    $shortcut.WorkingDirectory = $installDir
    $shortcut.IconLocation = Join-Path $installDir "ui\AppIcon.ico"
    $shortcut.Description = "Atticus — assistente local por voz e texto"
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
    Write-Host "Autostart não ativado (use -AutoStart para habilitar)." -ForegroundColor Gray
}

Write-Host ""
Write-Host "=== Instalação concluída ===" -ForegroundColor Green
Write-Host "Executável: $installDir\Atticus.exe"
Write-Host "Atalho global: Ctrl+Alt+Espaço"
Write-Host "Dados/Logs: $env:LOCALAPPDATA\Atticus\"
Write-Host ""
Write-Host "Para desinstalar, remova a pasta $installDir e os atalhos criados."
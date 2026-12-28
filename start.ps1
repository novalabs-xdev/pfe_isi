$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".env")) {
    Write-Host "Creation de .env depuis .env.example..."
    Copy-Item ".env.example" ".env"
    (Get-Content ".env") `
        -replace "^DJANGO_SECRET_KEY=$", "DJANGO_SECRET_KEY=dev-secret-key-suppfe-isi-suptech-2026-minimum-32-bytes" `
        -replace "^DJANGO_DEBUG=False$", "DJANGO_DEBUG=True" |
        Set-Content ".env"
}

Write-Host "Demarrage de SupPFE (PostgreSQL + Django + Frontend) avec Docker..."
docker compose up --build --remove-orphans @args

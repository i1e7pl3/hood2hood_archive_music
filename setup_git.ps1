# Скрипт для подключения к GitHub репозиторию
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Подключение к GitHub репозиторию" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Проверка наличия git
try {
    $gitVersion = git --version
    Write-Host "[OK] Git установлен: $gitVersion" -ForegroundColor Green
} catch {
    Write-Host "[ОШИБКА] Git не установлен или не найден в PATH" -ForegroundColor Red
    Write-Host "Пожалуйста, установите Git с https://git-scm.com/" -ForegroundColor Yellow
    Read-Host "Нажмите Enter для выхода"
    exit 1
}

# Инициализация репозитория
Write-Host ""
Write-Host "[1/6] Инициализация Git репозитория..." -ForegroundColor Yellow
if (Test-Path .git) {
    Write-Host "[INFO] Репозиторий уже инициализирован" -ForegroundColor Gray
} else {
    git init
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[OK] Репозиторий инициализирован" -ForegroundColor Green
    } else {
        Write-Host "[ОШИБКА] Не удалось инициализировать репозиторий" -ForegroundColor Red
        Read-Host "Нажмите Enter для выхода"
        exit 1
    }
}

# Добавление remote
Write-Host ""
Write-Host "[2/6] Добавление remote репозитория..." -ForegroundColor Yellow
git remote remove origin 2>$null
git remote add origin https://github.com/i1e7pl3/hood2hood_archive_music.git
if ($LASTEXITCODE -eq 0) {
    Write-Host "[OK] Remote репозиторий добавлен" -ForegroundColor Green
} else {
    Write-Host "[ОШИБКА] Не удалось добавить remote" -ForegroundColor Red
    Read-Host "Нажмите Enter для выхода"
    exit 1
}

# Проверка remote
Write-Host ""
Write-Host "[3/6] Проверка remote репозитория..." -ForegroundColor Yellow
git remote -v
Write-Host ""

# Добавление файлов
Write-Host "[4/6] Добавление файлов в staging..." -ForegroundColor Yellow
git add .
Write-Host "[OK] Файлы добавлены" -ForegroundColor Green

# Создание коммита
Write-Host ""
Write-Host "[5/6] Создание коммита..." -ForegroundColor Yellow
$hasChanges = git diff --cached --quiet
if (-not $hasChanges) {
    git commit -m "Initial commit - Music bot setup"
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[OK] Коммит создан" -ForegroundColor Green
    } else {
        Write-Host "[INFO] Не удалось создать коммит (возможно, нет изменений)" -ForegroundColor Gray
    }
} else {
    Write-Host "[INFO] Нет изменений для коммита" -ForegroundColor Gray
}

# Настройка ветки
Write-Host ""
Write-Host "[6/6] Настройка ветки main..." -ForegroundColor Yellow
git branch -M main
Write-Host "[OK] Ветка настроена" -ForegroundColor Green

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Настройка завершена!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Теперь выполните следующие команды:" -ForegroundColor Yellow
Write-Host ""
Write-Host "1. Если репозиторий на GitHub пустой:" -ForegroundColor White
Write-Host "   git push -u origin main" -ForegroundColor Cyan
Write-Host ""
Write-Host "2. Если в репозитории уже есть файлы:" -ForegroundColor White
Write-Host "   git pull origin main --allow-unrelated-histories" -ForegroundColor Cyan
Write-Host "   git push -u origin main" -ForegroundColor Cyan
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Read-Host "Нажмите Enter для выхода"


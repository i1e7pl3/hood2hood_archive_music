@echo off
chcp 65001 >nul
echo ========================================
echo Подключение к GitHub репозиторию
echo ========================================
echo.

REM Проверка наличия git
echo [Проверка] Проверка установки Git...
git --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo ========================================
    echo ОШИБКА: Git не установлен или не найден в PATH
    echo ========================================
    echo.
    echo Для подключения к GitHub репозиторию необходимо установить Git.
    echo.
    echo Инструкция по установке:
    echo 1. Перейдите на https://git-scm.com/download/win
    echo 2. Скачайте последнюю версию Git для Windows
    echo 3. Запустите установщик и следуйте инструкциям
    echo 4. При установке выберите опцию "Git from the command line and also from 3rd-party software"
    echo 5. После установки перезапустите терминал и запустите этот скрипт снова
    echo.
    echo Прямая ссылка для скачивания:
    echo https://github.com/git-for-windows/git/releases/latest
    echo.
    echo После установки Git выполните команду: git --version
    echo Для проверки установки.
    echo.
    echo ========================================
    pause
    exit /b 1
)
git --version
echo [OK] Git установлен
echo.

echo [1/6] Инициализация Git репозитория...
git init
if errorlevel 1 (
    echo ОШИБКА: Не удалось инициализировать репозиторий
    pause
    exit /b 1
)
echo OK

echo.
echo [2/6] Добавление remote репозитория...
git remote remove origin 2>nul
git remote add origin https://github.com/i1e7pl3/hood2hood_archive_music.git
if errorlevel 1 (
    echo ОШИБКА: Не удалось добавить remote
    pause
    exit /b 1
)
echo OK

echo.
echo [3/6] Проверка remote репозитория...
git remote -v
echo.

echo [4/6] Добавление файлов в staging...
git add .
if errorlevel 1 (
    echo ПРЕДУПРЕЖДЕНИЕ: Некоторые файлы не удалось добавить (возможно, они в .gitignore)
)
echo OK

echo.
echo [5/6] Создание коммита...
git commit -m "Initial commit - Music bot setup"
if errorlevel 1 (
    echo ПРЕДУПРЕЖДЕНИЕ: Не удалось создать коммит (возможно, нет изменений)
)
echo OK

echo.
echo [6/6] Настройка ветки main...
git branch -M main
echo OK

echo.
echo ========================================
echo Настройка завершена!
echo ========================================
echo.
echo Теперь выполните следующие команды:
echo.
echo   1. Если репозиторий на GitHub пустой:
echo      git push -u origin main
echo.
echo   2. Если в репозитории уже есть файлы:
echo      git pull origin main --allow-unrelated-histories
echo      git push -u origin main
echo.
echo ========================================
pause


# Инструкция по подключению к GitHub репозиторию

## ⚠️ ВАЖНО: Установка Git

**Если Git не установлен**, выполните следующие шаги:

1. **Скачайте Git для Windows:**
   - Перейдите на https://git-scm.com/download/win
   - Скачайте последнюю версию Git для Windows
   - Или используйте прямой ссылку: https://github.com/git-for-windows/git/releases/latest

2. **Установите Git:**
   - Запустите установщик
   - Выберите "Git from the command line and also from 3rd-party software" (рекомендуется)
   - Остальные настройки оставьте по умолчанию
   - Нажмите "Install"

3. **Проверьте установку:**
   - Откройте новый терминал (PowerShell или CMD)
   - Выполните команду: `git --version`
   - Должна появиться версия Git (например, `git version 2.42.0`)

4. **Настройте Git (если первый раз):**
   ```bash
   git config --global user.name "Ваше Имя"
   git config --global user.email "ваш.email@example.com"
   ```

**После установки Git** выполните следующие команды в терминале из папки проекта:

## 1. Инициализация Git (если еще не инициализирован)
```bash
git init
```

## 2. Добавление remote репозитория
```bash
git remote add origin https://github.com/i1e7pl3/hood2hood_archive_music.git
```

## 3. Проверка remote
```bash
git remote -v
```

## 4. Добавление всех файлов в staging
```bash
git add .
```

## 5. Создание первого коммита
```bash
git commit -m "Initial commit"
```

## 6. Переименование ветки в main (если нужно)
```bash
git branch -M main
```

## 7. Отправка в репозиторий
```bash
git push -u origin main
```

Если в репозитории уже есть файлы, может потребоваться сначала сделать pull:
```bash
git pull origin main --allow-unrelated-histories
```

Затем снова push:
```bash
git push -u origin main
```

## Альтернативный вариант (если репозиторий уже существует и нужно синхронизироваться)

Если в удаленном репозитории уже есть файлы:
```bash
git pull origin main --allow-unrelated-histories
git add .
git commit -m "Merge with remote repository"
git push -u origin main
```

## Проверка статуса
```bash
git status
```

## Просмотр истории коммитов
```bash
git log
```


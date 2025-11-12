# 🚀 Быстрый запуск Telegram-бота

## Шаг 1: Создание бота в Telegram

1. Найдите [@BotFather](https://t.me/BotFather) в Telegram
2. Отправьте `/newbot`
3. Введите имя бота (например: "Мой Музыкальный Бот")
4. Введите username бота (например: "my_music_bot")
5. **Сохраните токен** - он понадобится в следующем шаге

## Шаг 2: Настройка конфигурации

1. Скопируйте файл `config.py` в `config_local.py`:
```bash
cp config.py config_local.py
```

2. Откройте `config_local.py` и измените:
```python
BOT_TOKEN = "1234567890:ABCdefGHIjklMNOpqrsTUVwxyz"  # Ваш токен
ADMIN_IDS = [123456789]  # Ваш ID (получите у @userinfobot)
```

## Шаг 3: Установка зависимостей

```bash
pip install -r requirements.txt
```

## Шаг 4: Инициализация базы данных (опционально)

Для добавления примеров песен:
```bash
python init_db.py
```

## Шаг 5: Запуск бота

```bash
python bot.py
```

## ✅ Готово!

Бот запущен и готов к работе! Найдите его по username и отправьте `/start`

---

## 🔧 Получение вашего ID

1. Найдите [@userinfobot](https://t.me/userinfobot) в Telegram
2. Отправьте любое сообщение
3. Бот покажет ваш ID
4. Добавьте этот ID в `ADMIN_IDS` в файле `config_local.py`

## 🐛 Решение проблем

### Ошибка "Import telebot"
```bash
pip install pyTelegramBotAPI
```

### Ошибка "Token invalid"
- Проверьте правильность токена в `config_local.py`
- Убедитесь что бот не заблокирован

### Ошибка "Permission denied"
```bash
chmod +x bot.py
chmod +x init_db.py
```

## 📱 Тестирование

1. Найдите вашего бота в Telegram
2. Отправьте `/start`
3. Попробуйте поиск песен
4. Проверьте админ-панель (если вы администратор)

## 🌐 Развертывание на хостинге

### Heroku
```bash
heroku create your-bot-name
heroku config:set BOT_TOKEN=your_token
heroku config:set ADMIN_IDS=123456789
git push heroku main
```

### VPS
```bash
nohup python bot.py &
``` 
# Пример конфигурации Telegram-бота
# Скопируйте этот файл в config_local.py и измените настройки

# Токен бота (получите у @BotFather)
BOT_TOKEN = "8006971107:AAFziTqtekhrdGT5bvHGUXoWQfEX34O6uWk"

# ID администраторов (получите у @userinfobot)
ADMIN_IDS = [7693306774]

# Настройки файлов
MUSIC_FOLDER = "music"  # Папка для хранения песен
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB максимальный размер файла

# Настройки базы данных
DATABASE_PATH = "songs.db"

# Настройки логирования
LOG_LEVEL = "INFO"
LOG_FILE = "bot.log"

# Настройки поиска
MAX_SEARCH_RESULTS = 10
MAX_LYRICS_LENGTH = 4000  # Максимальная длина текста в одном сообщении

# Настройки FFmpeg (укажите путь к папке bin, если ffmpeg не в PATH)
# Например: FFMPEG_PATH = "C:\\ffmpeg\\bin"
# Или оставьте None, чтобы использовать системный PATH
FFMPEG_PATH = None 
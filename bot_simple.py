import telebot
import os
import logging
import json
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, Message, CallbackQuery
from typing import List, Dict, Optional

# Импорт конфигурации
try:
    from config_local import *
except ImportError:
    from config import *

# Настройка логирования
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Инициализация бота
bot = telebot.TeleBot(BOT_TOKEN)

# Создание папки для музыки если её нет
if not os.path.exists(MUSIC_FOLDER):
    os.makedirs(MUSIC_FOLDER)

# Файл для хранения информации о песнях
SONGS_FILE = "songs.json"

class SimpleMusicManager:
    def __init__(self, songs_file: str = SONGS_FILE):
        self.songs_file = songs_file
        self.songs = self.load_songs()
    
    def load_songs(self) -> List[Dict]:
        """Загрузка песен из JSON файла"""
        if os.path.exists(self.songs_file):
            try:
                with open(self.songs_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Ошибка загрузки песен: {e}")
                return []
        return []
    
    def save_songs(self):
        """Сохранение песен в JSON файл"""
        try:
            with open(self.songs_file, 'w', encoding='utf-8') as f:
                json.dump(self.songs, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Ошибка сохранения песен: {e}")
    
    def add_song(self, title: str, artist: str, file_path: str, lyrics: Optional[str] = None, added_by: Optional[int] = None) -> int:
        """Добавление новой песни"""
        song_id = len(self.songs) + 1
        
        song = {
            'id': song_id,
            'title': title,
            'artist': artist,
            'file_path': file_path,
            'lyrics': lyrics,
            'added_by': added_by,
            'is_approved': added_by in ADMIN_IDS if added_by else False
        }
        
        self.songs.append(song)
        self.save_songs()
        return song_id
    
    def search_songs(self, query: str, limit: int = MAX_SEARCH_RESULTS) -> List[Dict]:
        """Поиск песен по названию, исполнителю или тексту"""
        query = query.lower()
        results = []
        
        for song in self.songs:
            if not song.get('is_approved', False):
                continue
                
            # Поиск по названию
            if query in song['title'].lower():
                results.append(song)
                continue
            
            # Поиск по исполнителю
            if song['artist'] and query in song['artist'].lower():
                results.append(song)
                continue
            
            # Поиск по тексту
            if song['lyrics'] and query in song['lyrics'].lower():
                results.append(song)
                continue
        
        return results[:limit]
    
    def get_song_by_id(self, song_id: int) -> Optional[Dict]:
        """Получение песни по ID"""
        for song in self.songs:
            if song['id'] == song_id and song.get('is_approved', False):
                return song
        return None
    
    def get_pending_songs(self) -> List[Dict]:
        """Получение песен ожидающих модерации"""
        return [song for song in self.songs if not song.get('is_approved', False)]
    
    def approve_song(self, song_id: int) -> bool:
        """Одобрение песни"""
        for song in self.songs:
            if song['id'] == song_id:
                song['is_approved'] = True
                self.save_songs()
                return True
        return False
    
    def reject_song(self, song_id: int) -> bool:
        """Отклонение песни"""
        for i, song in enumerate(self.songs):
            if song['id'] == song_id:
                # Удаляем файл
                if os.path.exists(song['file_path']):
                    os.remove(song['file_path'])
                
                # Удаляем из списка
                del self.songs[i]
                self.save_songs()
                return True
        return False

# Инициализация менеджера песен
music_manager = SimpleMusicManager()

# Состояния пользователей для FSM
user_states = {}

class UserState:
    WAITING_FOR_SONG_FILE = "waiting_for_song_file"
    WAITING_FOR_SONG_TITLE = "waiting_for_song_title"
    WAITING_FOR_SONG_ARTIST = "waiting_for_song_artist"
    WAITING_FOR_SONG_LYRICS = "waiting_for_song_lyrics"

def is_admin(user_id: int) -> bool:
    """Проверка является ли пользователь администратором"""
    return user_id in ADMIN_IDS

def create_main_keyboard(user_id: int) -> InlineKeyboardMarkup:
    """Создание основной клавиатуры"""
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("🔍 Поиск песни", callback_data="search"),
    )
    
    if is_admin(user_id):
        keyboard.add(
            InlineKeyboardButton("⚙️ Админ-панель", callback_data="admin_panel")
        )
    
    return keyboard

def create_song_keyboard(song_id: int) -> InlineKeyboardMarkup:
    """Создание клавиатуры для песни"""
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("🎵 Скачать", callback_data=f"download_{song_id}"),
        InlineKeyboardButton("📜 Текст песни", callback_data=f"lyrics_{song_id}"),
        InlineKeyboardButton("⬅️ Назад", callback_data="main_menu")
    )
    return keyboard

@bot.message_handler(commands=['start'])
def start_command(message: Message):
    """Обработка команды /start"""
    user_id = message.from_user.id
    
    welcome_text = f"""
🎵 Добро пожаловать в Музыкальный бот!

Здесь вы можете:
• 🔍 Искать песни по названию или тексту
• 🎵 Скачивать песни в формате MP3
• 📜 Читать тексты песен

Выберите действие:
    """
    
    bot.reply_to(message, welcome_text, reply_markup=create_main_keyboard(user_id))

@bot.message_handler(commands=['help'])
def help_command(message: Message):
    """Обработка команды /help"""
    help_text = """
🎵 Помощь по использованию бота:

🔍 **Поиск песен:**
• По названию песни
• По имени исполнителя  
• По строчке из текста

📝 **Добавление песен:**
• Отправьте MP3 файл
• Укажите название и исполнителя
• Добавьте текст песни (опционально)

🎵 **Скачивание:**
• Нажмите кнопку "Скачать"
• Файл будет отправлен в чат

📜 **Текст песни:**
• Нажмите кнопку "Текст песни"
• Получите полный текст

⚙️ **Админ-функции:**
• Модерация добавленных песен
• Управление базой данных

Для начала работы нажмите /start
    """
    bot.reply_to(message, help_text)

@bot.callback_query_handler(func=lambda call: True)
def handle_callback(call: CallbackQuery):
    """Обработка callback запросов"""
    user_id = call.from_user.id
    
    if call.data == "search":
        handle_search(call)
    elif call.data == "add_song":
        handle_add_song_start(call)
    elif call.data == "admin_panel":
        if is_admin(user_id):
            handle_admin_panel(call)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет доступа к админ-панели")
    elif call.data == "main_menu":
        handle_main_menu(call)
    elif call.data.startswith("download_"):
        handle_download_song(call)
    elif call.data.startswith("lyrics_"):
        handle_show_lyrics(call)
    elif call.data.startswith("approve_"):
        if is_admin(user_id):
            handle_approve_song(call)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
    elif call.data.startswith("reject_"):
        if is_admin(user_id):
            handle_reject_song(call)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")

def handle_search(call: CallbackQuery):
    """Обработка поиска"""
    bot.edit_message_text(
        "🔍 Введите название песни, исполнителя или строчку из текста:",
        call.message.chat.id,
        call.message.message_id
    )
    
    # Устанавливаем состояние ожидания поискового запроса
    user_states[call.from_user.id] = "waiting_for_search_query"
    
    # Регистрируем обработчик для следующего сообщения
    bot.register_next_step_handler(call.message, process_search_query)

def process_search_query(message: Message):
    """Обработка поискового запроса"""
    user_id = message.from_user.id
    query = message.text.strip()
    
    if len(query) < 2:
        bot.reply_to(message, "❌ Поисковый запрос должен содержать минимум 2 символа")
        return
    
    # Удаляем состояние
    if user_id in user_states:
        del user_states[user_id]
    
    # Выполняем поиск
    results = music_manager.search_songs(query, limit=MAX_SEARCH_RESULTS)
    
    if not results:
        bot.reply_to(
            message,
            f"❌ По запросу '{query}' ничего не найдено.\nПопробуйте изменить поисковый запрос.",
            reply_markup=create_main_keyboard(user_id)
        )
        return
    
    # Отправляем результаты
    response_text = f"🔍 Результаты поиска по запросу '{query}':\n\n"
    
    for i, song in enumerate(results[:5], 1):  # Показываем первые 5 результатов
        response_text += f"{i}. **{song['title']}** - {song['artist']}\n"
    
    if len(results) > 5:
        response_text += f"\n... и ещё {len(results) - 5} результатов"
    
    # Создаем клавиатуру с результатами
    keyboard = InlineKeyboardMarkup(row_width=1)
    for song in results[:5]:
        keyboard.add(InlineKeyboardButton(
            f"🎵 {song['title']} - {song['artist']}", 
            callback_data=f"song_{song['id']}"
        ))
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="main_menu"))
    
    bot.reply_to(message, response_text, reply_markup=keyboard, parse_mode='Markdown')

def handle_add_song_start(call: CallbackQuery):
    """Начало процесса добавления песни"""
    bot.edit_message_text(
        "📝 Для добавления песни отправьте MP3 файл.\n\n"
        "⚠️ Требования к файлу:\n"
        "• Формат: MP3\n"
        f"• Размер: до {MAX_FILE_SIZE // (1024*1024)}MB\n"
        "• Качество: не менее 128kbps",
        call.message.chat.id,
        call.message.message_id
    )
    
    # Устанавливаем состояние ожидания файла
    user_states[call.from_user.id] = UserState.WAITING_FOR_SONG_FILE

def handle_main_menu(call: CallbackQuery):
    """Возврат в главное меню"""
    welcome_text = """
🎵 Главное меню

Выберите действие:
    """
    bot.edit_message_text(
        welcome_text,
        call.message.chat.id,
        call.message.message_id,
        reply_markup=create_main_keyboard(call.from_user.id)
    )

def handle_download_song(call: CallbackQuery):
    """Обработка скачивания песни"""
    song_id = int(call.data.split("_")[1])
    song = music_manager.get_song_by_id(song_id)
    
    if not song:
        bot.answer_callback_query(call.id, "❌ Песня не найдена")
        return
    
    try:
        with open(song['file_path'], 'rb') as audio:
            bot.send_audio(
                call.message.chat.id,
                audio,
                title=song['title'],
                performer=song['artist'],
                caption='@hood2hood_archive',
                reply_markup=create_song_keyboard(song_id)
            )
        bot.answer_callback_query(call.id, "✅ Песня отправлена")
    except Exception as e:
        logger.error(f"Ошибка при отправке песни {song_id}: {e}")
        bot.answer_callback_query(call.id, "❌ Ошибка при отправке песни")

def handle_show_lyrics(call: CallbackQuery):
    """Показ текста песни"""
    song_id = int(call.data.split("_")[1])
    song = music_manager.get_song_by_id(song_id)
    
    if not song:
        bot.answer_callback_query(call.id, "❌ Песня не найдена")
        return
    
    if not song['lyrics']:
        bot.answer_callback_query(call.id, "❌ Текст песни не найден")
        return
    
    # Разбиваем текст на части если он слишком длинный
    lyrics = song['lyrics']
    if len(lyrics) > MAX_LYRICS_LENGTH:
        parts = [lyrics[i:i+MAX_LYRICS_LENGTH] for i in range(0, len(lyrics), MAX_LYRICS_LENGTH)]
        for i, part in enumerate(parts):
            header = f"📜 {song['title']} - {song['artist']} (часть {i+1}/{len(parts)})\n\n"
            bot.send_message(call.message.chat.id, header + part)
    else:
        header = f"📜 {song['title']} - {song['artist']}\n\n"
        bot.send_message(call.message.chat.id, header + lyrics)
    
    bot.answer_callback_query(call.id, "✅ Текст песни отправлен")

def handle_admin_panel(call: CallbackQuery):
    """Обработка админ-панели"""
    pending_songs = music_manager.get_pending_songs()
    
    if not pending_songs:
        text = "⚙️ Админ-панель\n\n✅ Нет песен ожидающих модерации"
    else:
        text = f"⚙️ Админ-панель\n\n📝 Песни ожидающие модерации ({len(pending_songs)}):\n\n"
        for song in pending_songs:
            text += f"• **{song['title']}** - {song['artist']}\n"
            text += f"  ID: {song['id']}\n\n"
    
    keyboard = InlineKeyboardMarkup(row_width=2)
    for song in pending_songs:
        keyboard.add(
            InlineKeyboardButton(f"✅ {song['title'][:20]}", callback_data=f"approve_{song['id']}"),
            InlineKeyboardButton(f"❌ {song['title'][:20]}", callback_data=f"reject_{song['id']}")
        )
    
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="main_menu"))
    
    bot.edit_message_text(
        text,
        call.message.chat.id,
        call.message.message_id,
        reply_markup=keyboard,
        parse_mode='Markdown'
    )

def handle_approve_song(call: CallbackQuery):
    """Одобрение песни"""
    song_id = int(call.data.split("_")[1])
    
    if music_manager.approve_song(song_id):
        bot.answer_callback_query(call.id, "✅ Песня одобрена")
        # Обновляем админ-панель
        handle_admin_panel(call)
    else:
        bot.answer_callback_query(call.id, "❌ Ошибка при одобрении песни")

def handle_reject_song(call: CallbackQuery):
    """Отклонение песни"""
    song_id = int(call.data.split("_")[1])
    
    if music_manager.reject_song(song_id):
        bot.answer_callback_query(call.id, "❌ Песня отклонена")
        # Обновляем админ-панель
        handle_admin_panel(call)
    else:
        bot.answer_callback_query(call.id, "❌ Ошибка при отклонении песни")

@bot.message_handler(content_types=['audio', 'document'])
def handle_audio_file(message: Message):
    """Обработка загруженного аудио файла"""
    user_id = message.from_user.id
    
    if user_id not in user_states or user_states[user_id] != UserState.WAITING_FOR_SONG_FILE:
        bot.reply_to(message, "❌ Сначала нажмите 'Добавить песню' в главном меню")
        return
    
    # Получаем файл
    if message.audio:
        file_info = bot.get_file(message.audio.file_id)
        file_name = message.audio.file_name or f"audio_{message.audio.file_id}.mp3"
    elif message.document:
        file_info = bot.get_file(message.document.file_id)
        file_name = message.document.file_name
    else:
        bot.reply_to(message, "❌ Неподдерживаемый тип файла")
        return
    
    # Проверяем размер файла
    if message.audio and message.audio.file_size > MAX_FILE_SIZE:
        bot.reply_to(message, f"❌ Файл слишком большой. Максимальный размер: {MAX_FILE_SIZE // (1024*1024)}MB")
        return
    
    # Проверяем расширение файла
    if not file_name.lower().endswith('.mp3'):
        bot.reply_to(message, "❌ Поддерживаются только MP3 файлы")
        return
    
    try:
        # Скачиваем файл
        downloaded_file = bot.download_file(file_info.file_path)
        file_path = os.path.join(MUSIC_FOLDER, f"{user_id}_{file_name}")
        
        with open(file_path, 'wb') as new_file:
            new_file.write(downloaded_file)
        
        # Сохраняем путь к файлу в состоянии пользователя
        user_states[user_id] = {
            'state': UserState.WAITING_FOR_SONG_TITLE,
            'file_path': file_path
        }
        
        bot.reply_to(message, "✅ Файл загружен! Теперь введите название песни:")
        
    except Exception as e:
        logger.error(f"Ошибка при загрузке файла: {e}")
        bot.reply_to(message, "❌ Ошибка при загрузке файла")

@bot.message_handler(func=lambda message: True)
def handle_text_message(message: Message):
    """Обработка текстовых сообщений"""
    user_id = message.from_user.id
    
    # Проверяем состояние пользователя
    if user_id not in user_states:
        # Если нет состояния, проверяем поисковый запрос
        if user_states.get(user_id) == "waiting_for_search_query":
            process_search_query(message)
        return
    
    user_state = user_states[user_id]
    
    if isinstance(user_state, dict) and user_state.get('state') == UserState.WAITING_FOR_SONG_TITLE:
        # Ожидаем название песни
        title = message.text.strip()
        if len(title) < 2:
            bot.reply_to(message, "❌ Название песни должно содержать минимум 2 символа")
            return
        
        user_states[user_id] = {
            'state': UserState.WAITING_FOR_SONG_ARTIST,
            'file_path': user_state['file_path'],
            'title': title
        }
        
        bot.reply_to(message, "✅ Название сохранено! Теперь введите имя исполнителя:")
    
    elif isinstance(user_state, dict) and user_state.get('state') == UserState.WAITING_FOR_SONG_ARTIST:
        # Ожидаем исполнителя
        artist = message.text.strip()
        if len(artist) < 2:
            bot.reply_to(message, "❌ Имя исполнителя должно содержать минимум 2 символа")
            return
        
        user_states[user_id] = {
            'state': UserState.WAITING_FOR_SONG_LYRICS,
            'file_path': user_state['file_path'],
            'title': user_state['title'],
            'artist': artist
        }
        
        bot.reply_to(
            message,
            "✅ Исполнитель сохранен! Теперь отправьте текст песни (или нажмите /skip для пропуска):"
        )
    
    elif isinstance(user_state, dict) and user_state.get('state') == UserState.WAITING_FOR_SONG_LYRICS:
        # Ожидаем текст песни
        lyrics = message.text.strip()
        
        # Сохраняем песню
        song_id = music_manager.add_song(
            title=user_state['title'],
            artist=user_state['artist'],
            file_path=user_state['file_path'],
            lyrics=lyrics if lyrics != '/skip' else None,
            added_by=user_id
        )
        
        # Очищаем состояние пользователя
        del user_states[user_id]
        
        if is_admin(user_id):
            # Админы могут сразу одобрять песни
            music_manager.approve_song(song_id)
            bot.reply_to(
                message,
                f"✅ Песня '{user_state['title']}' успешно добавлена и одобрена!",
                reply_markup=create_main_keyboard(user_id)
            )
        else:
            bot.reply_to(
                message,
                f"✅ Песня '{user_state['title']}' успешно добавлена и отправлена на модерацию!\n"
                "Мы уведомим вас когда песня будет одобрена.",
                reply_markup=create_main_keyboard(user_id)
            )

@bot.message_handler(commands=['skip'])
def skip_lyrics(message: Message):
    """Пропуск добавления текста песни"""
    user_id = message.from_user.id
    
    if user_id not in user_states:
        return
    
    user_state = user_states[user_id]
    if isinstance(user_state, dict) and user_state.get('state') == UserState.WAITING_FOR_SONG_LYRICS:
        # Сохраняем песню без текста
        song_id = music_manager.add_song(
            title=user_state['title'],
            artist=user_state['artist'],
            file_path=user_state['file_path'],
            lyrics=None,
            added_by=user_id
        )
        
        # Очищаем состояние пользователя
        del user_states[user_id]
        
        if is_admin(user_id):
            music_manager.approve_song(song_id)
            bot.reply_to(
                message,
                f"✅ Песня '{user_state['title']}' успешно добавлена и одобрена!",
                reply_markup=create_main_keyboard(user_id)
            )
        else:
            bot.reply_to(
                message,
                f"✅ Песня '{user_state['title']}' успешно добавлена и отправлена на модерацию!\n"
                "Мы уведомим вас когда песня будет одобрена.",
                reply_markup=create_main_keyboard(user_id)
            )

if __name__ == "__main__":
    logger.info("Бот запущен")
    try:
        bot.polling(none_stop=True)
    except Exception as e:
        logger.error(f"Ошибка при запуске бота: {e}") 
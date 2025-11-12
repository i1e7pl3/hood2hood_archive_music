import telebot
import sqlite3
import os
import logging
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton
from typing import List, Dict, Optional
import json
import re
from telebot.apihelper import ApiTelegramException
import yt_dlp
import tempfile

# Импорт админ-функций
from admin_functions import (
    handle_admin_moderation, handle_admin_all_songs, handle_admin_add_song,
    handle_admin_stats, handle_edit_song, handle_delete_song,
    handle_admin_artists, handle_delete_artist,
    build_admin_artists_view, handle_admin_add_artist_prompt,
    admin_song_pages
)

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

class Database:
    def __init__(self, db_path: str = DATABASE_PATH):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """Инициализация базы данных"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Таблица исполнителей
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS artists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL
                )
            ''')
            # Таблица песен
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS songs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    artist_ids TEXT,
                    file_path TEXT NOT NULL,
                    lyrics TEXT,
                    image_path TEXT,
                    soundcloud_link TEXT,
                    youtube_link TEXT,
                    vk_link TEXT,
                    added_by INTEGER,
                    added_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    is_approved BOOLEAN DEFAULT 0
                )
            ''')
            # Таблица пользователей
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    last_name TEXT,
                    is_admin BOOLEAN DEFAULT 0,
                    join_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.commit()

    def add_artist(self, name: str) -> int:
        """Добавить нового исполнителя, возвращает id или -1 если уже есть"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            try:
                cursor.execute('INSERT INTO artists (name) VALUES (?)', (name.strip(),))
                conn.commit()
                return cursor.lastrowid
            except sqlite3.IntegrityError:
                # Уже есть такой исполнитель
                cursor.execute('SELECT id FROM artists WHERE name = ?', (name.strip(),))
                row = cursor.fetchone()
                return row[0] if row else -1

    def get_all_artists(self) -> list:
        """Получить список всех исполнителей"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT id, name FROM artists ORDER BY name')
            return cursor.fetchall()

    def get_artist_by_id(self, artist_id: int) -> str:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT name FROM artists WHERE id = ?', (artist_id,))
            row = cursor.fetchone()
            return row[0] if row else ''

    def delete_artist(self, artist_id: int) -> bool:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM artists WHERE id = ?', (artist_id,))
            conn.commit()
            return cursor.rowcount > 0
    
    def add_song(self, title: str, artist: str, file_path: str, lyrics: Optional[str] = None, 
                 soundcloud_link: Optional[str] = None, youtube_link: Optional[str] = None, 
                 vk_link: Optional[str] = None, image_path: Optional[str] = None, 
                 added_by: Optional[int] = None) -> int:
        """Добавление новой песни"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO songs (title, artist, file_path, lyrics, soundcloud_link, youtube_link, vk_link, image_path, added_by, is_approved)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (title, artist, file_path, lyrics, soundcloud_link, youtube_link, vk_link, image_path, added_by, added_by in ADMIN_IDS))
                
                song_id = cursor.lastrowid
                conn.commit()
                
                if song_id is None:
                    logging.error("cursor.lastrowid вернул None")
                    return -1
                
                logging.info(f"Песня добавлена с ID: {song_id}")
                return song_id
        except Exception as e:
            logging.error(f"Ошибка при добавлении песни в базу данных: {e}")
            return -1
    
    def normalize_text(self, text: str) -> str:
        """Нормализация текста: приведение к нижнему регистру, удаление знаков препинания"""
        if not text:
            return ''
        import re
        # Приводим к нижнему регистру (работает для кириллицы в Python)
        normalized = text.lower()
        # Удаляем знаки препинания, но оставляем пробелы
        normalized = re.sub(r'[^\w\s]', '', normalized)
        # Удаляем лишние пробелы
        normalized = ' '.join(normalized.split())
        return normalized
    
    def search_songs_by_title(self, query: str, limit: int = MAX_SEARCH_RESULTS) -> List[Dict]:
        """Поиск песен только по названию"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Нормализуем запрос для поиска без учета регистра
            query_normalized = self.normalize_text(query)
            
            # Получаем все одобренные песни и фильтруем в Python
            cursor.execute('''
                SELECT s.id, s.title, s.artist, s.file_path, s.lyrics, s.image_path
                FROM songs s
                WHERE s.is_approved = 1
            ''')
            
            results = []
            for row in cursor.fetchall():
                title_normalized = self.normalize_text(row[1] or '')
                if query_normalized in title_normalized:
                    results.append({
                        'id': row[0],
                        'title': row[1],
                        'artist': row[2],
                        'file_path': row[3],
                        'lyrics': row[4],
                        'image_path': row[5]
                    })
                    if len(results) >= limit:
                        break
            
            # Сортируем по названию (без учета регистра)
            results.sort(key=lambda x: self.normalize_text(x['title']))
            return results
    
    def search_songs_by_lyrics(self, query: str, limit: int = MAX_SEARCH_RESULTS) -> List[Dict]:
        """Поиск песен только по тексту"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Нормализуем запрос для поиска без учета регистра
            query_normalized = self.normalize_text(query)
            
            # Получаем все одобренные песни и фильтруем в Python
            cursor.execute('''
                SELECT s.id, s.title, s.artist, s.file_path, s.lyrics, s.image_path
                FROM songs s
                WHERE s.is_approved = 1 AND s.lyrics IS NOT NULL
            ''')
            
            results = []
            for row in cursor.fetchall():
                lyrics_normalized = self.normalize_text(row[4] or '')
                if query_normalized in lyrics_normalized:
                    results.append({
                        'id': row[0],
                        'title': row[1],
                        'artist': row[2],
                        'file_path': row[3],
                        'lyrics': row[4],
                        'image_path': row[5]
                    })
                    if len(results) >= limit:
                        break
            
            # Сортируем по названию (без учета регистра)
            results.sort(key=lambda x: self.normalize_text(x['title']))
            return results
    
    def search_songs(self, query: str, limit: int = MAX_SEARCH_RESULTS) -> List[Dict]:
        """Поиск песен по названию, исполнителю или тексту"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Нормализуем запрос для поиска без учета регистра
            query_normalized = self.normalize_text(query)
            
            # Получаем все одобренные песни и фильтруем в Python
            cursor.execute('''
                SELECT s.id, s.title, s.artist, s.file_path, s.lyrics, s.image_path
                FROM songs s
                WHERE s.is_approved = 1
            ''')
            
            results = []
            for row in cursor.fetchall():
                title_normalized = self.normalize_text(row[1] or '')
                artist_normalized = self.normalize_text(row[2] or '')
                lyrics_normalized = self.normalize_text(row[4] or '')
                
                if (query_normalized in title_normalized or 
                    query_normalized in artist_normalized or 
                    query_normalized in lyrics_normalized):
                    results.append({
                        'id': row[0],
                        'title': row[1],
                        'artist': row[2],
                        'file_path': row[3],
                        'lyrics': row[4],
                        'image_path': row[5]
                    })
                    if len(results) >= limit:
                        break
            
            # Сортируем по названию (без учета регистра)
            results.sort(key=lambda x: self.normalize_text(x['title']))
            return results
    
    def get_songs_by_artist(self, artist: str, limit: int = 50) -> List[Dict]:
        """Получение всех песен конкретного исполнителя"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Нормализуем запрос для поиска без учета регистра
            artist_normalized = self.normalize_text(artist)
            
            # Получаем все одобренные песни и фильтруем в Python
            cursor.execute('''
                SELECT s.id, s.title, s.artist, s.file_path, s.lyrics, s.image_path
                FROM songs s
                WHERE s.is_approved = 1
            ''')
            
            results = []
            for row in cursor.fetchall():
                song_artist_normalized = self.normalize_text(row[2] or '')
                if artist_normalized in song_artist_normalized:
                    results.append({
                        'id': row[0],
                        'title': row[1],
                        'artist': row[2],
                        'file_path': row[3],
                        'lyrics': row[4],
                        'image_path': row[5]
                    })
                    if len(results) >= limit:
                        break
            
            # Сортируем по названию (без учета регистра)
            results.sort(key=lambda x: self.normalize_text(x['title']))
            return results
    
    def get_song_by_id(self, song_id: int) -> Optional[Dict]:
        """Получение песни по ID"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, title, artist, file_path, lyrics, image_path, soundcloud_link, youtube_link, vk_link
                FROM songs
                WHERE id = ? AND is_approved = 1
            ''', (song_id,))
            
            row = cursor.fetchone()
            if row:
                return {
                    'id': row[0],
                    'title': row[1],
                    'artist': row[2],
                    'file_path': row[3],
                    'lyrics': row[4],
                    'image_path': row[5],
                    'soundcloud_link': row[6],
                    'youtube_link': row[7],
                    'vk_link': row[8]
                }
            return None
    
    def get_pending_songs(self) -> List[Dict]:
        """Получение песен ожидающих модерации"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT s.id, s.title, s.artist, s.added_by, u.username
                FROM songs s
                LEFT JOIN users u ON s.added_by = u.id
                WHERE s.is_approved = 0
                ORDER BY s.added_date DESC
            ''')
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'id': row[0],
                    'title': row[1],
                    'artist': row[2],
                    'added_by': row[3],
                    'username': row[4]
                })
            
            return results
    
    def approve_song(self, song_id: int) -> bool:
        """Одобрение песни"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Получаем информацию о песне
            cursor.execute('SELECT title, artist, lyrics FROM songs WHERE id = ?', (song_id,))
            song = cursor.fetchone()
            
            if song:
                # Одобряем песню
                cursor.execute('UPDATE songs SET is_approved = 1 WHERE id = ?', (song_id,))
                conn.commit()
                return True
            return False
    
    def reject_song(self, song_id: int) -> bool:
        """Отклонение песни"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Получаем путь к файлу
            cursor.execute('SELECT file_path FROM songs WHERE id = ?', (song_id,))
            result = cursor.fetchone()
            
            if result:
                # Удаляем файл
                file_path = result[0]
                if os.path.exists(file_path):
                    os.remove(file_path)
                
                # Удаляем из базы данных
                cursor.execute('DELETE FROM songs WHERE id = ?', (song_id,))
                conn.commit()
                return True
            return False
    
    def add_user(self, user_id: int, username: Optional[str] = None, first_name: Optional[str] = None, last_name: Optional[str] = None):
        """Добавление пользователя"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO users (id, username, first_name, last_name)
                VALUES (?, ?, ?, ?)
            ''', (user_id, username, first_name, last_name))
            conn.commit()
    
    def get_all_songs(self) -> List[Dict]:
        """Получение всех песен для админ-панели"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT s.id, s.title, s.artist, s.is_approved, s.added_date, s.added_by, u.username
                FROM songs s
                LEFT JOIN users u ON s.added_by = u.id
                ORDER BY s.added_date DESC
            ''')
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'id': row[0],
                    'title': row[1],
                    'artist': row[2],
                    'is_approved': row[3],
                    'added_date': row[4],
                    'added_by': row[5],
                    'username': row[6]
                })
            
            return results
    
    def update_song(self, song_id: int, title: Optional[str] = None, artist: Optional[str] = None, lyrics: Optional[str] = None, 
                   soundcloud_link: Optional[str] = None, youtube_link: Optional[str] = None, 
                   vk_link: Optional[str] = None, image_path: Optional[str] = None) -> bool:
        """Обновление информации о песне"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Строим динамический запрос
            updates = []
            params = []
            
            if title is not None:
                updates.append("title = ?")
                params.append(title)
            if artist is not None:
                updates.append("artist = ?")
                params.append(artist)
            if lyrics is not None:
                updates.append("lyrics = ?")
                params.append(lyrics)
            if soundcloud_link is not None:
                updates.append("soundcloud_link = ?")
                params.append(soundcloud_link)
            if youtube_link is not None:
                updates.append("youtube_link = ?")
                params.append(youtube_link)
            if vk_link is not None:
                updates.append("vk_link = ?")
                params.append(vk_link)
            if image_path is not None:
                updates.append("image_path = ?")
                params.append(image_path)
            
            if not updates:
                return False
            
            params.append(song_id)
            query = f"UPDATE songs SET {', '.join(updates)} WHERE id = ?"
            
            cursor.execute(query, params)
            conn.commit()
            return cursor.rowcount > 0
    
    def delete_song(self, song_id: int) -> bool:
        """Удаление песни"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Получаем пути к файлам
            cursor.execute('SELECT file_path, image_path FROM songs WHERE id = ?', (song_id,))
            result = cursor.fetchone()
            
            if result:
                # Удаляем файлы
                file_path, image_path = result
                if file_path and os.path.exists(file_path):
                    os.remove(file_path)
                if image_path and os.path.exists(image_path):
                    os.remove(image_path)
                
                # Удаляем из базы данных
                cursor.execute('DELETE FROM songs WHERE id = ?', (song_id,))
                conn.commit()
                return True
            return False

# Инициализация базы данных
db = Database()

# Состояния пользователей для FSM
user_states = {}

# История навигации для каждого пользователя
navigation_history = {}

# Сессии результатов поиска для пагинации
search_sessions = {}

class UserState:
    WAITING_FOR_SONG_FILE = "waiting_for_song_file"
    WAITING_FOR_SONG_URL = "waiting_for_song_url"
    WAITING_FOR_SONG_TITLE = "waiting_for_song_title"
    WAITING_FOR_SONG_ARTIST = "waiting_for_song_artist"
    WAITING_FOR_SONG_LYRICS = "waiting_for_song_lyrics"
    WAITING_FOR_SOUNDCLOUD_LINK = "waiting_for_soundcloud_link"
    WAITING_FOR_YOUTUBE_LINK = "waiting_for_youtube_link"
    WAITING_FOR_VK_LINK = "waiting_for_vk_link"
    WAITING_FOR_SONG_PHOTO = "waiting_for_song_photo"
    SELECTING_ARTISTS = "selecting_artists"

def is_admin(user_id: int) -> bool:
    """Проверка является ли пользователь администратором"""
    return user_id in ADMIN_IDS

def download_audio_from_url(url: str, output_path: str) -> Dict[str, any]:
    """
    Скачивание аудио по ссылке (YouTube, SoundCloud и др.)
    Возвращает словарь с информацией о треке или None в случае ошибки
    """
    try:
        # Очищаем URL от параметров плейлиста для YouTube
        if 'youtube.com' in url or 'youtu.be' in url:
            # Извлекаем только ID видео
            import re
            video_id_match = re.search(r'(?:v=|\/)([0-9A-Za-z_-]{11}).*', url)
            if video_id_match:
                video_id = video_id_match.group(1)
                url = f"https://www.youtube.com/watch?v={video_id}"
                logger.info(f"Очищенный URL: {url}")
        # Пробуем найти ffmpeg в разных местах
        ffmpeg_path = None
        
        # Сначала проверяем настройку из config
        if hasattr(globals(), 'FFMPEG_PATH') and FFMPEG_PATH:
            if os.path.exists(os.path.join(FFMPEG_PATH, 'ffmpeg.exe')):
                ffmpeg_path = os.path.join(FFMPEG_PATH, 'ffmpeg.exe')
        
        # Если не найден в настройках, ищем в стандартных местах
        if not ffmpeg_path:
            possible_paths = [
                'ffmpeg',  # В PATH
                'C:\\ffmpeg\\bin\\ffmpeg.exe',
                'C:\\Program Files\\ffmpeg\\bin\\ffmpeg.exe',
                os.path.join(os.path.dirname(__file__), 'ffmpeg', 'bin', 'ffmpeg.exe'),
            ]
            
            for path in possible_paths:
                if path == 'ffmpeg':
                    # Проверяем через which/where
                    import shutil
                    if shutil.which('ffmpeg'):
                        ffmpeg_path = 'ffmpeg'
                        break
                elif os.path.exists(path):
                    ffmpeg_path = path
                    break
        
        ydl_opts = {
            'format': 'bestaudio/best',
            'outtmpl': output_path,
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'quiet': False,  # Включаем вывод для отладки
            'no_warnings': False,
            'noplaylist': True,  # Не скачивать плейлисты
            'extract_flat': False,
            'socket_timeout': 30,  # Таймаут для соединения
        }
        
        # Если найден путь к ffmpeg, указываем его
        if ffmpeg_path and ffmpeg_path != 'ffmpeg':
            # yt-dlp нужен путь к папке, а не к файлу
            ffmpeg_dir = os.path.dirname(ffmpeg_path)
            ydl_opts['ffmpeg_location'] = ffmpeg_dir
            logger.info(f"Используется FFmpeg из: {ffmpeg_dir}")
            
            # Проверяем, что файлы действительно существуют
            ffmpeg_exe = os.path.join(ffmpeg_dir, 'ffmpeg.exe')
            ffprobe_exe = os.path.join(ffmpeg_dir, 'ffprobe.exe')
            if not os.path.exists(ffmpeg_exe):
                logger.error(f"FFmpeg.exe не найден по пути: {ffmpeg_exe}")
            if not os.path.exists(ffprobe_exe):
                logger.error(f"FFprobe.exe не найден по пути: {ffprobe_exe}")
        elif not ffmpeg_path:
            logger.warning("FFmpeg не найден! Скачивание может не работать.")
            logger.warning("Проверьте, что FFmpeg установлен в папке ffmpeg\\bin\\ или добавлен в PATH")
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            # Получаем информацию о треке
            logger.info(f"Начинаю скачивание с URL: {url}")
            info = ydl.extract_info(url, download=False)
            logger.info(f"Информация о треке получена: {info.get('title', 'Unknown')}")
            
            # Скачиваем файл
            logger.info("Начинаю загрузку файла...")
            try:
                ydl.download([url])
                logger.info("Файл загружен, начинаю конвертацию...")
            except Exception as download_error:
                logger.error(f"Ошибка при загрузке: {download_error}")
                raise
            
            # Формируем путь к скачанному файлу
            # yt-dlp может изменить расширение, поэтому ищем файл
            base_name = os.path.splitext(output_path)[0]
            downloaded_file = base_name + '.mp3'
            
            logger.info(f"Ищу файл: {downloaded_file}")
            if not os.path.exists(downloaded_file):
                # Пробуем найти файл с другим расширением
                logger.info("Файл .mp3 не найден, ищу другие форматы...")
                for ext in ['.m4a', '.webm', '.opus', '.ogg']:
                    alt_file = base_name + ext
                    if os.path.exists(alt_file):
                        logger.info(f"Найден файл: {alt_file}")
                        downloaded_file = alt_file
                        break
                
                # Если все еще не найден, ищем любой файл с базовым именем
                if not os.path.exists(downloaded_file):
                    import glob
                    pattern = base_name + '.*'
                    found_files = glob.glob(pattern)
                    if found_files:
                        downloaded_file = found_files[0]
                        logger.info(f"Найден файл по паттерну: {downloaded_file}")
            
            if not os.path.exists(downloaded_file):
                logger.error(f"Файл не найден после скачивания. Базовое имя: {base_name}")
                raise FileNotFoundError(f"Скачанный файл не найден: {downloaded_file}")
            
            logger.info(f"Файл успешно скачан: {downloaded_file}")
            return {
                'file_path': downloaded_file,
                'title': info.get('title', 'Unknown'),
                'artist': info.get('uploader', info.get('channel', info.get('artist', 'Unknown'))),
                'duration': info.get('duration', 0),
                'thumbnail': info.get('thumbnail'),
                'description': info.get('description', ''),
            }
    except yt_dlp.utils.DownloadError as e:
        logger.error(f"Ошибка yt-dlp при скачивании: {e}")
        logger.error(f"URL: {url}")
        return None
    except FileNotFoundError as e:
        logger.error(f"Файл не найден после скачивания: {e}")
        return None
    except Exception as e:
        logger.error(f"Ошибка при скачивании аудио: {e}", exc_info=True)
        return None

def is_url(text: str) -> bool:
    """Проверка, является ли текст URL"""
    url_pattern = re.compile(
        r'^https?://'  # http:// or https://
        r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'  # domain...
        r'localhost|'  # localhost...
        r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # ...or ip
        r'(?::\d+)?'  # optional port
        r'(?:/?|[/?]\S+)$', re.IGNORECASE)
    return url_pattern.match(text) is not None

def add_to_navigation_history(user_id: int, current_page: str, data: dict = None):
    """Добавление страницы в историю навигации"""
    if user_id not in navigation_history:
        navigation_history[user_id] = []
    
    # Добавляем текущую страницу в историю
    navigation_history[user_id].append({
        'page': current_page,
        'data': data or {}
    })
    
    # Ограничиваем историю 10 страницами
    if len(navigation_history[user_id]) > 10:
        navigation_history[user_id] = navigation_history[user_id][-10:]

def get_previous_page(user_id: int):
    """Получение предыдущей страницы из истории"""
    if user_id not in navigation_history or len(navigation_history[user_id]) < 2:
        return None, None
    
    # Удаляем текущую страницу и возвращаем предыдущую
    navigation_history[user_id].pop()
    previous = navigation_history[user_id][-1]
    return previous['page'], previous['data']

def clear_navigation_history(user_id: int):
    """Очистка истории навигации пользователя"""
    if user_id in navigation_history:
        navigation_history[user_id] = []

def create_back_keyboard():
    """Создание клавиатуры с кнопкой назад"""
    keyboard = InlineKeyboardMarkup(row_width=1)
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    return keyboard

def create_main_keyboard(user_id: int) -> InlineKeyboardMarkup:
    """Создание основной клавиатуры"""
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("🔍 Поиск песни", callback_data="search")
    )
    
    if is_admin(user_id):
        keyboard.add(
            InlineKeyboardButton("⚙️ Админ-панель", callback_data="admin_panel")
        )
    
    return keyboard

def create_search_keyboard() -> InlineKeyboardMarkup:
    """Создание клавиатуры выбора типа поиска"""
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("📝 По названию", callback_data="search_by_title"),
        InlineKeyboardButton("📜 По тексту", callback_data="search_by_lyrics")
    )
    keyboard.add(InlineKeyboardButton("🎤 По исполнителю", callback_data="search_by_artist"))
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    return keyboard

def create_artist_keyboard(artists: List[str] = None) -> InlineKeyboardMarkup:
    """Создание клавиатуры выбора исполнителя"""
    keyboard = InlineKeyboardMarkup(row_width=2)
    
    if artists is None:
        artists = [name for _, name in db.get_all_artists()]
    
    buttons = []
    for name in artists:
        if not name:
            continue
        buttons.append(InlineKeyboardButton(f"🎤 {name}", callback_data=f"artist_{name}"))
    
    if buttons:
        keyboard.add(*buttons)
    
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    return keyboard

def create_add_song_artist_keyboard(selected_artists: List[str] = None) -> InlineKeyboardMarkup:
    """Создание клавиатуры выбора исполнителей при добавлении песни"""
    if selected_artists is None:
        selected_artists = []
    
    keyboard = InlineKeyboardMarkup(row_width=2)
    
    # Список доступных исполнителей из базы
    available_artists = [name for _, name in db.get_all_artists()]
    
    buttons = []
    for artist in available_artists:
        if not artist:
            continue
        if artist in selected_artists:
            # Если исполнитель уже выбран, показываем его как выбранного
            buttons.append(InlineKeyboardButton(
                f"✅ {artist}", 
                callback_data=f"add_artist_{artist}"
            ))
        else:
            # Если исполнитель не выбран, показываем обычную кнопку
            buttons.append(InlineKeyboardButton(
                f"🎤 {artist}", 
                callback_data=f"add_artist_{artist}"
            ))
    
    # Добавляем кнопки для кастомных исполнителей, которых нет в базе
    for artist in selected_artists:
        if artist not in available_artists:
            buttons.append(InlineKeyboardButton(
                f"✅ {artist}",
                callback_data=f"add_artist_{artist}"
            ))
    
    if buttons:
        keyboard.add(*buttons)
    
    # Кнопка для завершения выбора исполнителей
    if selected_artists:
        keyboard.add(InlineKeyboardButton(
            f"✅ Готово ({len(selected_artists)} выбрано)", 
            callback_data="finish_artists"
        ))
    
    # Кнопка для добавления кастомного исполнителя
    keyboard.add(InlineKeyboardButton(
        "➕ Добавить другого исполнителя", 
        callback_data="add_custom_artist"
    ))
    
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    return keyboard

def create_reply_keyboard(user_id: int = None) -> ReplyKeyboardMarkup:
    """Создание постоянной клавиатуры внизу экрана"""
    keyboard = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    keyboard.add(
        KeyboardButton("🏠 Старт"),
        KeyboardButton("🔍 Поиск песни")
    )


def create_song_keyboard(song_id: int) -> InlineKeyboardMarkup:
    """Создание клавиатуры для песни"""
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("🎵 Скачать", callback_data=f"download_{song_id}"),
        InlineKeyboardButton("📜 Текст песни", callback_data=f"lyrics_{song_id}")
    )
    
    # Добавляем кнопки для музыкальных платформ
    song = db.get_song_by_id(song_id)
    if song:
        platform_buttons = []
        if song.get('soundcloud_link'):
            platform_buttons.append(InlineKeyboardButton("🎧 SoundCloud", url=song['soundcloud_link']))
        if song.get('youtube_link'):
            platform_buttons.append(InlineKeyboardButton("📺 YouTube", url=song['youtube_link']))
        if song.get('vk_link'):
            platform_buttons.append(InlineKeyboardButton("💙 ВКонтакте", url=song['vk_link']))
        
        if platform_buttons:
            keyboard.add(*platform_buttons)
    
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    return keyboard

@bot.message_handler(commands=['start'])
def start_command(message: Message):
    """Обработка команды /start"""
    user_id = message.from_user.id
    
    # Добавляем пользователя в базу данных
    db.add_user(
        user_id=user_id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        last_name=message.from_user.last_name
    )
    
    welcome_text = f"""
🎵 Добро пожаловать в Музыкальный бот!

Здесь вы можете:
• 🔍 Искать песни по названию или тексту
• 🎵 Скачивать песни в формате MP3
• 📜 Читать тексты песен
• 🎤 Искать песни по исполнителям
"""
    
    if is_admin(user_id):
        welcome_text += "\n⚙️ Администраторы могут добавлять новые песни через админ-панель."
    
    welcome_text += "\n\nВыберите действие:"
    
    bot.send_message(
        message.chat.id, 
        welcome_text, 
        reply_markup=create_main_keyboard(user_id),
        parse_mode='Markdown'
    )
    
    # Отправляем постоянную клавиатуру
    bot.send_message(
        message.chat.id,
        "Выберите действие на клавиатуре ниже:",
        reply_markup=create_reply_keyboard(user_id)
    )

@bot.message_handler(commands=['help'])
def help_command(message: Message):
    """Обработка команды /help"""
    help_text = """
🎵 Помощь по использованию бота:

🔍 **Поиск песен:**
• По названию песни
• По имени исполнителя  
• По строчке из текста
• По популярным исполнителям

🎵 **Скачивание:**
• Нажмите кнопку "Скачать"
• Файл будет отправлен в чат

📜 **Текст песни:**
• Нажмите кнопку "Текст песни"
• Получите полный текст

⚙️ **Админ-функции:**
• Добавление новых песен
• Модерация добавленных песен
• Управление базой данных

Для начала работы нажмите /start
    """
    bot.send_message(message.chat.id, help_text)

@bot.callback_query_handler(func=lambda call: True)
def handle_callback(call: CallbackQuery):
    """Обработка callback запросов"""
    user_id = call.from_user.id
    
    # Добавляем отладочную информацию
    logging.info(f"Получен callback: {call.data} от пользователя {user_id}")
    
    # Проверяем специфичные префиксы первыми
    if call.data.startswith("artist_"):
        handle_artist_search(call)
    elif call.data.startswith("add_artist_"):
        handle_add_artist_selection(call)
    elif call.data.startswith("song_"):
        handle_song_selection(call)
    elif call.data.startswith("download_"):
        handle_download_song(call)
    elif call.data.startswith("lyrics_"):
        handle_show_lyrics(call)
    elif call.data.startswith("edit_title_") or call.data.startswith("edit_artist_") or call.data.startswith("edit_lyrics_") or call.data.startswith("edit_soundcloud_") or call.data.startswith("edit_youtube_") or call.data.startswith("edit_vk_") or call.data.startswith("edit_photo_"):
        if is_admin(user_id):
            handle_edit_field(call, db, bot)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
    elif call.data.startswith("edit_"):
        if is_admin(user_id):
            handle_edit_song(call, db, bot)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
    elif call.data.startswith("delete_"):
        if is_admin(user_id):
            handle_delete_song(call, db, bot)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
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
    elif call.data.startswith("search_results_page_"):
        try:
            page = int(call.data.split("_")[-1])
        except (ValueError, IndexError):
            bot.answer_callback_query(call.id, "❌ Ошибка страницы")
        else:
            handle_search_results_page(call, page)
    # Общие callback
    elif call.data == "search":
        handle_search_menu(call)
    elif call.data == "search_by_title":
        handle_search_by_title(call)
    elif call.data == "search_by_lyrics":
        handle_search_by_lyrics(call)
    elif call.data == "search_by_artist":
        handle_search_by_artist_menu(call)
    elif call.data == "finish_artists":
        handle_finish_artists_selection(call)
    elif call.data == "add_custom_artist":
        handle_add_custom_artist(call)
    elif call.data == "admin_panel":
        if is_admin(user_id):
            handle_admin_panel(call)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет доступа к админ-панели")
    elif call.data == "main_menu":
        handle_main_menu(call)
    elif call.data == "go_back":
        handle_go_back(call)
    elif call.data == "admin_moderation":
        if is_admin(user_id):
            handle_admin_moderation(call, db, bot)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
    elif call.data == "admin_all_songs":
        if is_admin(user_id):
            current_page = admin_song_pages.get(user_id, 1)
            handle_admin_all_songs(call, db, bot, add_to_navigation_history, page=current_page)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
    elif call.data.startswith("admin_all_songs_page_"):
        if is_admin(user_id):
            try:
                page = int(call.data.split("_")[-1])
            except (ValueError, IndexError):
                page = 1
            handle_admin_all_songs(call, db, bot, add_to_navigation_history, page=page, add_history=False)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
    elif call.data == "admin_add_song":
        if is_admin(user_id):
            handle_admin_add_song(call, bot, user_states)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
    elif call.data == "admin_add_file":
        if is_admin(user_id):
            try:
                bot.edit_message_text(
                    "📁 Загрузка файла\n\n"
                    "Отправьте MP3 файл песни:",
                    call.message.chat.id,
                    call.message.message_id,
                    reply_markup=create_back_keyboard()
                )
            except ApiTelegramException as e:
                if "message is not modified" not in str(e):
                    raise
            user_states[user_id] = UserState.WAITING_FOR_SONG_FILE
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
    elif call.data == "admin_add_url":
        if is_admin(user_id):
            try:
                bot.edit_message_text(
                    "🔗 Скачивание по ссылке\n\n"
                    "Отправьте ссылку на песню (YouTube, SoundCloud и др.):",
                    call.message.chat.id,
                    call.message.message_id,
                    reply_markup=create_back_keyboard()
                )
            except ApiTelegramException as e:
                if "message is not modified" not in str(e):
                    raise
            user_states[user_id] = UserState.WAITING_FOR_SONG_URL
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
    elif call.data == "admin_stats":
        if is_admin(user_id):
            handle_admin_stats(call, db, bot)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
    elif call.data == "admin_artists":
        if is_admin(user_id):
            state = user_states.get(user_id)
            if isinstance(state, dict) and state.get('state') == 'admin_adding_artist':
                user_states.pop(user_id, None)
            handle_admin_artists(call, db, bot)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
    elif call.data == "admin_add_artist":
        if is_admin(user_id):
            handle_admin_add_artist_prompt(call, bot)
            user_states[user_id] = {
                'state': 'admin_adding_artist',
                'chat_id': call.message.chat.id,
                'message_id': call.message.message_id
            }
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
    elif call.data.startswith("delete_artist_"):
        if is_admin(user_id):
            handle_delete_artist(call, db, bot)
        else:
            bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
    elif call.data.startswith("select_artist_"):
        handle_select_artist(call)
    elif call.data == "finish_artist_select":
        handle_finish_artist_select(call)
    elif call.data == "add_artist_from_select":
        handle_add_artist_from_select(call)
    else:
        # Если callback не распознан, логируем его
        logging.warning(f"Неизвестный callback: {call.data}")
        bot.answer_callback_query(call.id, "❌ Неизвестная команда")

def handle_search_menu(call: CallbackQuery):
    """Показ меню выбора типа поиска"""
    user_id = call.from_user.id
    
    # Добавляем в историю навигации
    add_to_navigation_history(user_id, "main_menu")
    
    try:
        bot.edit_message_text(
            "🔍 Выберите тип поиска:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=create_search_keyboard()
        )
    except ApiTelegramException as e:
        if "message is not modified" in str(e):
            # Сообщение уже такое же, просто отвечаем на callback
            bot.answer_callback_query(call.id)
        else:
            raise

def handle_search_by_title(call: CallbackQuery):
    """Обработка поиска по названию"""
    user_id = call.from_user.id
    
    # Добавляем в историю навигации
    add_to_navigation_history(user_id, "search")
    
    keyboard = InlineKeyboardMarkup().add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    try:
        bot.edit_message_text(
            "🔍 Введите название песни:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=keyboard
        )
    except ApiTelegramException as e:
        if "message is not modified" not in str(e):
            raise
    
    # Устанавливаем состояние ожидания поискового запроса
    user_states[call.from_user.id] = "waiting_for_search_title"
    
    # Регистрируем обработчик для следующего сообщения
    bot.register_next_step_handler(call.message, lambda msg: process_search_query(msg, "title"))

def handle_search_by_lyrics(call: CallbackQuery):
    """Обработка поиска по тексту"""
    user_id = call.from_user.id
    
    # Добавляем в историю навигации
    add_to_navigation_history(user_id, "search")
    
    keyboard = InlineKeyboardMarkup().add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    try:
        bot.edit_message_text(
            "🔍 Введите строчку из текста:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=keyboard
        )
    except ApiTelegramException as e:
        if "message is not modified" not in str(e):
            raise
    
    # Устанавливаем состояние ожидания поискового запроса
    user_states[call.from_user.id] = "waiting_for_search_lyrics"
    
    # Регистрируем обработчик для следующего сообщения
    bot.register_next_step_handler(call.message, lambda msg: process_search_query(msg, "lyrics"))

def handle_search_by_artist_menu(call: CallbackQuery):
    """Показ меню выбора исполнителя"""
    user_id = call.from_user.id
    
    # Добавляем в историю навигации
    add_to_navigation_history(user_id, "search")
    
    artist_records = db.get_all_artists()
    artist_names = [name for _, name in artist_records if name]
    
    if not artist_names:
        keyboard = InlineKeyboardMarkup().add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
        try:
            bot.edit_message_text(
                "❌ В базе пока нет исполнителей. Добавьте их через админ-панель или выберите другой тип поиска.",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=keyboard
            )
        except ApiTelegramException as e:
            if "message is not modified" not in str(e):
                raise
        return
    
    try:
        bot.edit_message_text(
            "🎤 Выберите исполнителя:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=create_artist_keyboard(artist_names)
        )
    except ApiTelegramException as e:
        if "message is not modified" in str(e):
            # Сообщение уже такое же, просто отвечаем на callback
            bot.answer_callback_query(call.id)
        else:
            raise

def handle_artist_search(call: CallbackQuery):
    """Обработка поиска по исполнителю"""
    artist = call.data.replace("artist_", "")
    songs = db.get_songs_by_artist(artist)
    
    if not songs:
        keyboard = InlineKeyboardMarkup(row_width=1)
        keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="search_by_artist"))
        keyboard.add(InlineKeyboardButton("🏠 Главное меню", callback_data="main_menu"))
        bot.edit_message_text(
            f"❌ Песни исполнителя '{artist}' не найдены",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=keyboard
        )
        return
    
    # Отправляем результаты с фотографиями
    send_search_results_with_photos(call, songs, artist=artist)
    # Удаление сообщения убрано, чтобы результаты не исчезали

def handle_main_menu(call: CallbackQuery):
    """Возврат в главное меню"""
    welcome_text = """
🎵 Главное меню

Выберите действие:
    """
    try:
        bot.edit_message_text(
            welcome_text,
            call.message.chat.id,
            call.message.message_id,
            reply_markup=create_main_keyboard(call.from_user.id),
            parse_mode='Markdown'
        )
    except ApiTelegramException as e:
        if "message is not modified" in str(e):
            # Сообщение уже такое же, просто отвечаем на callback
            bot.answer_callback_query(call.id)
        else:
            # Если не удалось отредактировать сообщение, отправляем новое
            logging.warning(f"Не удалось отредактировать сообщение: {e}")
            try:
                bot.send_message(
                    call.message.chat.id,
                    welcome_text,
                    reply_markup=create_main_keyboard(call.from_user.id),
                    parse_mode='Markdown'
                )
            except:
                pass
    except Exception as e:
        # Если не удалось отредактировать сообщение, отправляем новое
        logging.warning(f"Не удалось отредактировать сообщение: {e}")
        try:
            bot.send_message(
                call.message.chat.id,
                welcome_text,
                reply_markup=create_main_keyboard(call.from_user.id),
                parse_mode='Markdown'
            )
        except:
            pass

def handle_download_song(call: CallbackQuery):
    """Обработка скачивания песни"""
    try:
        song_id = int(call.data.split("_")[1])
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "❌ Неверный ID песни")
        return
    song = db.get_song_by_id(song_id)
    if not song:
        bot.answer_callback_query(call.id, "❌ Песня не найдена")
        return
    if not song['file_path'] or not os.path.exists(song['file_path']):
        bot.answer_callback_query(call.id, "❌ Файл песни не найден. Возможно, он был удалён.")
        bot.send_message(call.message.chat.id, f"❌ Файл для песни '{song['title']}' не найден. Пожалуйста, добавьте песню заново.")
        return
    
    try:
        bot.answer_callback_query(call.id, "⏳ Отправляю песню...", show_alert=False)
    except ApiTelegramException as e:
        if "query is too old" not in str(e):
            logger.warning(f"Не удалось ответить на callback перед отправкой песни {song_id}: {e}")
    
    try:
        with open(song['file_path'], 'rb') as audio:
            try:
                bot.send_chat_action(call.message.chat.id, 'upload_audio')
            except Exception:
                pass
            bot.send_audio(
                call.message.chat.id,
                audio,
                title=song['title'],
                performer=song['artist'],
                caption='@hood2hood_archive'
            )
        bot.send_message(
            call.message.chat.id,
            f"✅ Песня '{song['title']}' отправлена.",
            disable_notification=True
        )
    except Exception as e:
        logger.error(f"Ошибка при отправке песни {song_id}: {e}", exc_info=True)
        bot.send_message(
            call.message.chat.id,
            f"❌ Не удалось отправить песню '{song['title']}'. Попробуйте позже."
        )

def handle_show_lyrics(call: CallbackQuery):
    """Показ текста песни"""
    try:
        song_id = int(call.data.split("_")[1])
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "❌ Неверный ID песни")
        return
    
    song = db.get_song_by_id(song_id)
    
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
    user_id = call.from_user.id
    
    # Добавляем в историю навигации
    add_to_navigation_history(user_id, "main_menu")
    
    pending_songs = db.get_pending_songs()
    all_songs = db.get_all_songs()
    
    text = "⚙️ Админ-панель\n\n"
    
    if pending_songs:
        text += f"📝 Песни ожидающие модерации ({len(pending_songs)}):\n"
        for song in pending_songs[:3]:  # Показываем первые 3
            text += f"• **{song['title']}** - {song['artist']}\n"
        if len(pending_songs) > 3:
            text += f"... и ещё {len(pending_songs) - 3}\n"
        text += "\n"
    
    text += f"📊 Всего песен: {len(all_songs)}\n"
    text += f"✅ Одобрено: {len([s for s in all_songs if s['is_approved']])}\n"
    text += f"⏳ Ожидает: {len([s for s in all_songs if not s['is_approved']])}\n"
    
    keyboard = InlineKeyboardMarkup(row_width=2)
    
    # Кнопки для модерации
    if pending_songs:
        keyboard.add(
            InlineKeyboardButton("📝 Модерация", callback_data="admin_moderation"),
            InlineKeyboardButton("📊 Все песни", callback_data="admin_all_songs")
        )
    else:
        keyboard.add(InlineKeyboardButton("📊 Все песни", callback_data="admin_all_songs"))
    
    keyboard.add(
        InlineKeyboardButton("➕ Добавить песню", callback_data="admin_add_song"),
        InlineKeyboardButton("🎤 Управление исполнителями", callback_data="admin_artists")
    )
    keyboard.add(InlineKeyboardButton("📈 Статистика", callback_data="admin_stats"))
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    
    try:
        bot.edit_message_text(
            text,
            call.message.chat.id,
            call.message.message_id,
            reply_markup=keyboard,
            parse_mode='Markdown'
        )
    except ApiTelegramException as e:
        if "message is not modified" in str(e):
            # Сообщение уже такое же, просто отвечаем на callback
            bot.answer_callback_query(call.id)
        else:
            raise

def handle_approve_song(call: CallbackQuery):
    """Одобрение песни"""
    try:
        song_id = int(call.data.split("_")[1])
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "❌ Неверный ID песни")
        return
    
    if db.approve_song(song_id):
        bot.answer_callback_query(call.id, "✅ Песня одобрена")
        # Обновляем админ-панель
        handle_admin_panel(call)
    else:
        bot.answer_callback_query(call.id, "❌ Ошибка при одобрении песни")

def handle_reject_song(call: CallbackQuery):
    """Отклонение песни"""
    try:
        song_id = int(call.data.split("_")[1])
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "❌ Неверный ID песни")
        return
    
    if db.reject_song(song_id):
        bot.answer_callback_query(call.id, "❌ Песня отклонена")
        # Обновляем админ-панель
        handle_admin_panel(call)
    else:
        bot.answer_callback_query(call.id, "❌ Ошибка при отклонении песни")

def handle_song_selection(call: CallbackQuery):
    """Обработка выбора песни"""
    try:
        song_id = int(call.data.split('_')[1])
    except (ValueError, IndexError):
        logging.error(f"Неверный формат callback данных: {call.data}")
        return
    
    song = db.get_song_by_id(song_id)
    if not song:
        bot.answer_callback_query(call.id, "❌ Песня не найдена")
        return
    
    # Формируем текст с информацией о песне
    song_text = f"🎵 **{song['title']}**\n"
    song_text += f"👤 **Исполнитель:** {song['artist']}\n\n"
    
    # Добавляем ссылки на платформы, если они есть
    if song.get('soundcloud_link'):
        song_text += f"🔊 [SoundCloud]({song['soundcloud_link']})\n"
    if song.get('youtube_link'):
        song_text += f"📺 [YouTube]({song['youtube_link']})\n"
    if song.get('vk_link'):
        song_text += f"💬 [VK]({song['vk_link']})\n"
    
    # Создаем клавиатуру с действиями
    keyboard = create_song_keyboard(song_id)
    
    # Проверяем, есть ли картинка у песни
    if song.get('image_path') and os.path.exists(song['image_path']):
        try:
            with open(song['image_path'], 'rb') as photo:
                bot.send_photo(
                    call.message.chat.id,
                    photo,
                    caption=song_text,
                    reply_markup=keyboard,
                    parse_mode='Markdown'
                )
                # Удаляем предыдущее сообщение с результатами поиска
                try:
                    bot.delete_message(call.message.chat.id, call.message.message_id)
                except:
                    pass
        except Exception as e:
            logging.error(f"Ошибка при отправке фото для песни {song_id}: {e}")
            # Если не удалось отправить фото, отправляем текстом
            try:
                bot.edit_message_text(
                    song_text,
                    call.message.chat.id,
                    call.message.message_id,
                    reply_markup=keyboard,
                    parse_mode='Markdown'
                )
            except Exception as edit_error:
                logging.error(f"Ошибка при редактировании сообщения: {edit_error}")
                # Если не удалось отредактировать, отправляем новое сообщение
                bot.send_message(
                    call.message.chat.id,
                    song_text,
                    reply_markup=keyboard,
                    parse_mode='Markdown'
                )
    else:
        # Если картинки нет, отправляем текстом
        try:
            bot.edit_message_text(
                song_text,
                call.message.chat.id,
                call.message.message_id,
                reply_markup=keyboard,
                parse_mode='Markdown'
            )
        except Exception as e:
            logging.error(f"Ошибка при редактировании сообщения: {e}")
            # Если не удалось отредактировать, отправляем новое сообщение
            bot.send_message(
                call.message.chat.id,
                song_text,
                reply_markup=keyboard,
                parse_mode='Markdown'
            )

@bot.message_handler(func=lambda message: message.text is not None and message.text.strip() in ["🏠 Старт", "🔍 Поиск песни"])
def handle_reply_buttons(message: Message):
    """Обработка постоянных кнопок"""
    user_id = message.from_user.id
    
    if message.text == "🏠 Старт":
        # Возвращаемся в главное меню
        welcome_text = """
🎵 Главное меню

Выберите действие:
        """
        bot.send_message(
            message.chat.id, 
            welcome_text, 
            reply_markup=create_main_keyboard(user_id),
            parse_mode='Markdown'
        )
    
    elif message.text == "🔍 Поиск песни":
        # Показываем меню выбора типа поиска
        bot.send_message(
            message.chat.id,
            "🔍 Выберите тип поиска:",
            reply_markup=create_search_keyboard()
        )

@bot.message_handler(content_types=['audio', 'document'])
def handle_audio_file(message: Message):
    """Обработка загруженного аудио файла"""
    user_id = message.from_user.id
    
    # Проверяем права доступа
    if not is_admin(user_id):
        bot.send_message(message.chat.id, "❌ У вас нет прав для добавления песен. Эта функция доступна только администраторам.")
        return
    
    if user_id not in user_states or user_states[user_id] != UserState.WAITING_FOR_SONG_FILE:
        bot.send_message(message.chat.id, "❌ Сначала нажмите 'Добавить песню' в админ-панели")
        return
    
    # Получаем файл
    if message.audio:
        file_info = bot.get_file(message.audio.file_id)
        file_name = message.audio.file_name or f"audio_{message.audio.file_id}.mp3"
    elif message.document:
        file_info = bot.get_file(message.document.file_id)
        file_name = message.document.file_name
    else:
        bot.send_message(message.chat.id, "❌ Неподдерживаемый тип файла")
        return
    
    # Проверяем размер файла
    if message.audio and message.audio.file_size > MAX_FILE_SIZE:
        bot.send_message(message.chat.id, f"❌ Файл слишком большой. Максимальный размер: {MAX_FILE_SIZE // (1024*1024)}MB")
        return
    
    # Проверяем расширение файла
    if not file_name.lower().endswith('.mp3'):
        bot.send_message(message.chat.id, "❌ Поддерживаются только MP3 файлы")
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
        
        bot.send_message(message.chat.id, "✅ Файл загружен! Теперь введите название песни:")
        
    except Exception as e:
        logger.error(f"Ошибка при загрузке файла: {e}")
        bot.send_message(message.chat.id, "❌ Ошибка при загрузке файла")

@bot.message_handler(commands=['skip'])
def skip_lyrics(message: Message):
    """Пропуск добавления текста песни и других полей"""
    user_id = message.from_user.id
    
    logging.info(f"Команда /skip от пользователя {user_id}")
    
    if user_id not in user_states:
        logging.info(f"Пользователь {user_id} не найден в состояниях")
        return
    
    user_state = user_states[user_id]
    logging.info(f"Состояние пользователя {user_id}: {user_state}")
    
    if isinstance(user_state, dict):
        current_state = user_state.get('state')
        logging.info(f"Текущее состояние: {current_state}")
        
        if current_state == UserState.SELECTING_ARTISTS:
            # Если пользователь находится в состоянии выбора исполнителей, 
            # предлагаем выбрать хотя бы одного
            bot.send_message(message.chat.id, "❌ Выберите хотя бы одного исполнителя перед продолжением")
            
        elif current_state == UserState.WAITING_FOR_SONG_PHOTO:
            # Пропускаем фото и завершаем добавление
            logging.info(f"Обрабатываем пропуск фото для пользователя {user_id}")
            try:
                logging.info(f"Добавляем песню в базу данных: {user_state}")
                
                # Определяем ссылки на платформы
                youtube_link = user_state.get('youtube_link')
                soundcloud_link = user_state.get('soundcloud_link')
                vk_link = user_state.get('vk_link')
                
                # Если была скачана по ссылке, определяем платформу
                if user_state.get('downloaded_url'):
                    url = user_state['downloaded_url']
                    if 'youtube.com' in url or 'youtu.be' in url:
                        youtube_link = url
                    elif 'soundcloud.com' in url:
                        soundcloud_link = url
                    elif 'vk.com' in url or 'vkontakte.ru' in url:
                        vk_link = url
                
                # Скачиваем обложку если есть
                image_path = None
                if user_state.get('thumbnail'):
                    try:
                        import urllib.request
                        image_ext = os.path.splitext(user_state['thumbnail'])[1] or '.jpg'
                        image_path = os.path.join(MUSIC_FOLDER, f"image_{user_id}_{user_state['title'].replace(' ', '_')[:30]}{image_ext}")
                        urllib.request.urlretrieve(user_state['thumbnail'], image_path)
                    except Exception as e:
                        logger.warning(f"Не удалось скачать обложку: {e}")
                
                song_id = db.add_song(
                    title=user_state['title'],
                    artist=user_state['artist'],
                    file_path=user_state['file_path'],
                    lyrics=user_state.get('lyrics'),
                    soundcloud_link=soundcloud_link,
                    youtube_link=youtube_link,
                    vk_link=vk_link,
                    image_path=image_path,
                    added_by=user_id
                )
                
                logging.info(f"Песня добавлена с ID: {song_id}")
                
                if song_id is None or song_id == -1:
                    logging.error(f"Ошибка: song_id = {song_id}")
                    bot.send_message(message.chat.id, "❌ Ошибка при добавлении песни в базу данных")
                    return
                
                # Очищаем состояние пользователя
                del user_states[user_id]
                logging.info(f"Состояние пользователя {user_id} очищено")
                
                if is_admin(user_id):
                    # Админы могут сразу одобрять песни
                    db.approve_song(song_id)
                    logging.info(f"Песня {song_id} одобрена админом {user_id}")
                    bot.send_message(
                        message.chat.id,
                        f"✅ Песня '{user_state['title']}' успешно добавлена и одобрена!",
                        reply_markup=create_main_keyboard(user_id)
                    )
                else:
                    logging.info(f"Песня {song_id} отправлена на модерацию пользователем {user_id}")
                    bot.send_message(
                        message.chat.id,
                        f"✅ Песня '{user_state['title']}' успешно добавлена и отправлена на модерацию!\n"
                        "Мы уведомим вас когда песня будет одобрена.",
                        reply_markup=create_main_keyboard(user_id)
                    )
            except Exception as e:
                logging.error(f"Ошибка при добавлении песни: {e}")
                bot.send_message(message.chat.id, f"❌ Ошибка при добавлении песни: {e}")
                return

@bot.message_handler(func=lambda message: message.text is not None and True)
def handle_text_message(message: Message):
    """Обработка текстовых сообщений"""
    user_id = message.from_user.id
    
    # Добавляем отладочную информацию
    logging.info(f"Получено текстовое сообщение от пользователя {user_id}: '{message.text}'")
    logging.info(f"Состояние пользователя: {user_states.get(user_id, 'Нет состояния')}")
    
    # Проверяем состояние пользователя
    if user_id not in user_states:
        # Если нет состояния, проверяем поисковые запросы
        if user_states.get(user_id) == "waiting_for_search_query":
            process_search_query(message)
        elif user_states.get(user_id) == "waiting_for_search_title":
            process_search_query(message, "title")
        elif user_states.get(user_id) == "waiting_for_search_lyrics":
            process_search_query(message, "lyrics")
        return
    
    # Проверяем состояние ожидания ссылки для скачивания
    if isinstance(user_states.get(user_id), str) and user_states[user_id] == UserState.WAITING_FOR_SONG_URL:
        if not is_admin(user_id):
            bot.send_message(message.chat.id, "❌ У вас нет прав для добавления песен")
            del user_states[user_id]
            return
        
        url = message.text.strip()
        if not is_url(url):
            bot.send_message(message.chat.id, "❌ Это не похоже на ссылку. Пожалуйста, отправьте корректную ссылку.")
            return
        
        # Отправляем сообщение о начале скачивания
        status_msg = bot.send_message(message.chat.id, "⏳ Скачиваю аудио... Это может занять некоторое время.\n\nПожалуйста, подождите...")
        
        try:
            # Создаем временный файл для скачивания
            import time
            temp_file = os.path.join(MUSIC_FOLDER, f"temp_{user_id}_{int(time.time())}.mp3")
            
            # Скачиваем аудио
            logger.info(f"Начинаю скачивание для пользователя {user_id}, URL: {url}")
            track_info = download_audio_from_url(url, temp_file)
            
            if track_info and os.path.exists(track_info['file_path']):
                # Переименовываем файл в постоянное имя
                final_file_path = os.path.join(MUSIC_FOLDER, f"{user_id}_{track_info['title'].replace(' ', '_')[:50]}.mp3")
                if os.path.exists(final_file_path):
                    os.remove(final_file_path)
                os.rename(track_info['file_path'], final_file_path)
                track_info['file_path'] = final_file_path
                
                # Обновляем сообщение
                bot.edit_message_text(
                    f"✅ Аудио скачано!\n\n"
                    f"🎵 Название: {track_info['title']}\n"
                    f"👤 Исполнитель: {track_info['artist']}\n\n"
                    f"Теперь введите название песни (или нажмите /skip чтобы использовать '{track_info['title']}'):",
                    status_msg.chat.id,
                    status_msg.message_id
                )
                
                # Сохраняем информацию о треке в состоянии
                user_states[user_id] = {
                    'state': UserState.WAITING_FOR_SONG_TITLE,
                    'file_path': final_file_path,
                    'downloaded_title': track_info['title'],
                    'downloaded_artist': track_info['artist'],
                    'downloaded_url': url,
                    'thumbnail': track_info.get('thumbnail')
                }
            else:
                error_msg = "❌ Не удалось скачать аудио. Проверьте ссылку и попробуйте снова."
                logger.error(f"track_info is None для URL: {url}")
                bot.edit_message_text(
                    error_msg + "\n\nВозможные причины:\n"
                    "• Неверная ссылка\n"
                    "• Видео недоступно или удалено\n"
                    "• Проблемы с FFmpeg\n"
                    "• Проблемы с сетью",
                    status_msg.chat.id,
                    status_msg.message_id
                )
                del user_states[user_id]
        except Exception as e:
            logger.error(f"Ошибка при скачивании аудио: {e}", exc_info=True)
            error_details = str(e)
            # Упрощаем сообщение об ошибке для пользователя
            if "ffmpeg" in error_details.lower() or "ffprobe" in error_details.lower():
                user_error = "❌ Проблема с FFmpeg. Проверьте, что FFmpeg установлен правильно."
            elif "unavailable" in error_details.lower() or "private" in error_details.lower():
                user_error = "❌ Видео недоступно или приватное."
            elif "network" in error_details.lower() or "connection" in error_details.lower():
                user_error = "❌ Проблема с сетью. Попробуйте позже."
            else:
                user_error = f"❌ Ошибка: {error_details[:100]}"
            
            bot.edit_message_text(
                user_error + "\n\nПроверьте логи бота для деталей.",
                status_msg.chat.id,
                status_msg.message_id
            )
            del user_states[user_id]
        return
    
    user_state = user_states[user_id]
    
    # Проверяем состояние редактирования
    if isinstance(user_state, dict) and user_state.get('state', '').startswith('editing_'):
        handle_edit_field_input(message, user_state)
        return
    
    # Проверяем состояние добавления исполнителя из выбора
    if isinstance(user_state, dict) and user_state.get('state') == 'admin_adding_artist':
        name = message.text.strip()
        if len(name) < 2:
            bot.send_message(message.chat.id, "❌ Имя исполнителя должно содержать минимум 2 символа")
            return
        
        artist_id = db.add_artist(name)
        if artist_id == -1:
            bot.send_message(message.chat.id, f"ℹ️ Исполнитель '{name}' уже существует в базе.")
        else:
            bot.send_message(message.chat.id, f"✅ Исполнитель '{name}' добавлен.")
        
        chat_id = user_state.get('chat_id', message.chat.id)
        message_id = user_state.get('message_id')
        
        if message_id:
            text, keyboard = build_admin_artists_view(db)
            try:
                bot.edit_message_text(
                    text,
                    chat_id,
                    message_id,
                    reply_markup=keyboard
                )
            except ApiTelegramException as e:
                if "message is not modified" not in str(e):
                    logging.error(f"Ошибка при обновлении списка исполнителей: {e}")
                    bot.send_message(chat_id, text, reply_markup=keyboard)
        user_states.pop(user_id, None)
        
        history = navigation_history.get(user_id)
        if history and history[-1]['page'] == "admin_artists":
            history.pop()
        if 'add_to_navigation_history' in globals():
            current_history = navigation_history.get(user_id, [])
            if not current_history or current_history[-1]['page'] != "admin_panel":
                add_to_navigation_history(user_id, "admin_panel")
        return
    
    if isinstance(user_state, dict) and user_state.get('state') == 'adding_artist_from_select':
        name = message.text.strip()
        if len(name) < 2:
            bot.send_message(message.chat.id, "❌ Имя исполнителя слишком короткое")
            return
        artist_id = db.add_artist(name)
        if artist_id == -1:
            bot.send_message(message.chat.id, "❌ Такой исполнитель уже есть")
        else:
            bot.send_message(message.chat.id, f"✅ Исполнитель '{name}' добавлен!")
        # Возвращаемся к выбору исполнителей
        user_states[user_id] = {
            'state': 'selecting_artists_db',
            'file_path': user_state['file_path'],
            'title': user_state['title'],
            'selected_artist_ids': user_state.get('selected_artist_ids', [])
        }
        keyboard = create_artist_select_keyboard(user_states[user_id]['selected_artist_ids'])
        bot.send_message(
            message.chat.id,
            "Выберите исполнителей:",
            reply_markup=keyboard
        )
        return
    
    # Проверяем состояние выбора исполнителей из базы
    if isinstance(user_state, dict) and user_state.get('state') == 'selecting_artists_db':
        title = message.text.strip()
        if len(title) < 2:
            bot.send_message(message.chat.id, "❌ Название песни должно содержать минимум 2 символа")
            return
        user_states[user_id] = {
            'state': 'selecting_artists_db',
            'file_path': user_state['file_path'],
            'title': title,
            'selected_artist_ids': []
        }
        keyboard = create_artist_select_keyboard([])
        bot.send_message(
            message.chat.id,
            "✅ Название сохранено! Теперь выберите исполнителей:",
            reply_markup=keyboard
        )
        return
    
    if isinstance(user_state, dict) and user_state.get('state') == UserState.WAITING_FOR_SONG_TITLE:
        # Ожидаем название песни
        title = message.text.strip()
        
        # Если пользователь отправил /skip и есть скачанное название, используем его
        if title == '/skip' and user_state.get('downloaded_title'):
            title = user_state['downloaded_title']
        elif len(title) < 2:
            bot.send_message(message.chat.id, "❌ Название песни должно содержать минимум 2 символа")
            return
        
        # Если есть скачанный исполнитель, предлагаем его использовать
        if user_state.get('downloaded_artist'):
            user_states[user_id] = {
                'state': UserState.SELECTING_ARTISTS,
                'file_path': user_state['file_path'],
                'title': title,
                'selected_artists': [user_state['downloaded_artist']],
                'downloaded_url': user_state.get('downloaded_url'),
                'thumbnail': user_state.get('thumbnail')
            }
        else:
            user_states[user_id] = {
                'state': UserState.SELECTING_ARTISTS,
                'file_path': user_state['file_path'],
                'title': title,
                'selected_artists': [],
                'downloaded_url': user_state.get('downloaded_url'),
                'thumbnail': user_state.get('thumbnail')
            }
        
        keyboard = create_add_song_artist_keyboard(user_states[user_id].get('selected_artists', []))
        bot.send_message(
            message.chat.id, 
            "✅ Название сохранено! Теперь выберите исполнителей:",
            reply_markup=keyboard
        )
    
    elif isinstance(user_state, dict) and user_state.get('state') == UserState.WAITING_FOR_SONG_ARTIST:
        # Ожидаем исполнителя (кастомного)
        artist = message.text.strip()
        if len(artist) < 2:
            bot.send_message(message.chat.id, "❌ Имя исполнителя должно содержать минимум 2 символа")
            return
        
        # Добавляем кастомного исполнителя к уже выбранным
        selected_artists = user_state.get('selected_artists', [])
        if artist not in selected_artists:
            selected_artists.append(artist)
        
        # Возвращаемся к клавиатуре выбора исполнителей
        user_states[user_id] = {
            'state': UserState.SELECTING_ARTISTS,
            'file_path': user_state['file_path'],
            'title': user_state['title'],
            'selected_artists': selected_artists
        }
        
        keyboard = create_add_song_artist_keyboard(selected_artists)
        bot.send_message(
            message.chat.id,
            f"✅ Исполнитель '{artist}' добавлен! Выберите исполнителей:",
            reply_markup=keyboard
        )
    

def process_search_query(message: Message, search_type: str = "general"):
    """Обработка поискового запроса"""
    user_id = message.from_user.id
    query = message.text.strip()
    
    if len(query) < 2:
        bot.send_message(message.chat.id, "❌ Поисковый запрос должен содержать минимум 2 символа")
        return
    
    # Удаляем состояние
    if user_id in user_states:
        del user_states[user_id]
    
    # Выполняем поиск в зависимости от типа
    if search_type == "title":
        results = db.search_songs_by_title(query, limit=MAX_SEARCH_RESULTS)
    elif search_type == "lyrics":
        results = db.search_songs_by_lyrics(query, limit=MAX_SEARCH_RESULTS)
    else:
        results = db.search_songs(query, limit=MAX_SEARCH_RESULTS)
    
    if not results:
        search_type_text = "названию" if search_type == "title" else "тексту" if search_type == "lyrics" else "запросу"
        bot.send_message(
            message.chat.id,
            f"❌ По {search_type_text} '{query}' ничего не найдено.\nПопробуйте изменить поисковый запрос.",
            reply_markup=create_main_keyboard(user_id)
        )
        return
    
    # Отправляем результаты с фотографиями
    search_type_text = "названию" if search_type == "title" else "тексту" if search_type == "lyrics" else "запросу"
    send_search_results_with_photos(message, results, query=query, search_type=search_type_text)

def handle_add_song_start(call: CallbackQuery):
    """Начало процесса добавления песни"""
    user_id = call.from_user.id
    
    # Добавляем в историю навигации
    add_to_navigation_history(user_id, "main_menu")
    
    bot.edit_message_text(
        "📝 Для добавления песни отправьте MP3 файл.\n\n"
        "⚠️ Требования к файлу:\n"
        "• Формат: MP3\n"
        f"• Размер: до {MAX_FILE_SIZE // (1024*1024)}MB\n"
        "• Качество: не менее 128kbps",
        call.message.chat.id,
        call.message.message_id,
        reply_markup=create_back_keyboard()
    )
    
    # Устанавливаем состояние ожидания файла
    user_states[call.from_user.id] = UserState.WAITING_FOR_SONG_FILE

def handle_edit_song(call: CallbackQuery, db, bot):
    """Обработка редактирования песни"""
    try:
        song_id = int(call.data.split("_")[1])
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "❌ Неверный ID песни")
        return
    
    user_id = call.from_user.id
    
    # Добавляем в историю навигации
    add_to_navigation_history(user_id, "admin_all_songs")
    
    song = db.get_song_by_id(song_id)
    
    if not song:
        bot.answer_callback_query(call.id, "❌ Песня не найдена")
        return
    
    text = f"""
✏️ Редактирование песни

🎵 **{song['title']}** - {song['artist']}

Выберите что хотите изменить:
    """
    
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("📝 Название", callback_data=f"edit_title_{song_id}"),
        InlineKeyboardButton("👤 Исполнитель", callback_data=f"edit_artist_{song_id}"),
        InlineKeyboardButton("📜 Текст", callback_data=f"edit_lyrics_{song_id}"),
    )
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    
    bot.edit_message_text(
        text,
        call.message.chat.id,
        call.message.message_id,
        reply_markup=keyboard,
        parse_mode='Markdown'
    )

def handle_edit_field(call: CallbackQuery, db, bot):
    """Обработка редактирования конкретного поля"""
    try:
        parts = call.data.split("_")
        field = parts[1]
        song_id = int(parts[2])
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "❌ Неверный формат данных")
        return
    
    user_id = call.from_user.id
    
    # Добавляем в историю навигации
    add_to_navigation_history(user_id, "edit_song", {"song_id": song_id})
    
    song = db.get_song_by_id(song_id)
    if not song:
        bot.answer_callback_query(call.id, "❌ Песня не найдена")
        return
    
    # Специальная обработка для фото
    if field == 'photo':
        handle_edit_photo(call, db, bot, song_id)
        return
    
    field_names = {
        'title': 'название',
        'artist': 'исполнителя',
        'lyrics': 'текст песни',
        'soundcloud': 'ссылку на SoundCloud',
        'youtube': 'ссылку на YouTube',
        'vk': 'ссылку на ВКонтакте'
    }
    
    field_name = field_names.get(field, field)
    current_value = song.get(field, '')
    
    text = f"""
✏️ Редактирование {field_name}

🎵 **{song['title']}** - {song['artist']}

Текущее значение: {current_value or 'не указано'}

Отправьте новое значение:
    """
    
    # Устанавливаем состояние для редактирования
    user_states[call.from_user.id] = {
        'state': f'editing_{field}',
        'song_id': song_id,
        'field': field
    }
    
    keyboard = InlineKeyboardMarkup().add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    bot.edit_message_text(
        text,
        call.message.chat.id,
        call.message.message_id,
        reply_markup=keyboard,
        parse_mode='Markdown'
    )

def handle_edit_photo(call: CallbackQuery, db, bot, song_id: int):
    """Обработка редактирования фото"""
    song = db.get_song_by_id(song_id)
    if not song:
        bot.answer_callback_query(call.id, "❌ Песня не найдена")
        return
    
    current_photo = song.get('image_path', '')
    
    text = f"""
🖼️ Редактирование фото

🎵 **{song['title']}** - {song['artist']}

Текущее фото: {'установлено' if current_photo else 'не установлено'}

Отправьте новое фото:
    """
    
    # Устанавливаем состояние для редактирования фото
    user_states[call.from_user.id] = {
        'state': 'editing_photo',
        'song_id': song_id
    }
    
    keyboard = InlineKeyboardMarkup().add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    bot.edit_message_text(
        text,
        call.message.chat.id,
        call.message.message_id,
        reply_markup=keyboard,
        parse_mode='Markdown'
    )

def handle_edit_field_input(message: Message, user_state: dict):
    """Обработка ввода нового значения для редактирования поля"""
    user_id = message.from_user.id
    song_id = user_state['song_id']
    field = user_state['field']
    new_value = message.text.strip()
    
    # Валидация в зависимости от поля
    if field in ['title', 'artist'] and len(new_value) < 2:
        bot.send_message(message.chat.id, f"❌ {field} должен содержать минимум 2 символа")
        return
    
    if field in ['soundcloud', 'youtube', 'vk'] and new_value and not new_value.startswith(('http://', 'https://')):
        bot.send_message(message.chat.id, f"❌ Ссылка должна начинаться с http:// или https://")
        return
    
    # Обновляем поле в базе данных
    update_data = {}
    if field == 'title':
        update_data['title'] = new_value
    elif field == 'artist':
        update_data['artist'] = new_value
    elif field == 'lyrics':
        update_data['lyrics'] = new_value
    elif field == 'soundcloud':
        update_data['soundcloud_link'] = new_value
    elif field == 'youtube':
        update_data['youtube_link'] = new_value
    elif field == 'vk':
        update_data['vk_link'] = new_value
    
    if db.update_song(song_id, **update_data):
        # Очищаем состояние
        del user_states[user_id]
        
        # Получаем обновленную песню
        song = db.get_song_by_id(song_id)
        if song:
            bot.send_message(
                message.chat.id,
                f"✅ Поле успешно обновлено!\n\n"
                f"🎵 **{song['title']}** - {song['artist']}",
                reply_markup=create_main_keyboard(user_id),
                parse_mode='Markdown'
            )
        else:
            bot.send_message(
                message.chat.id,
                "✅ Поле успешно обновлено!",
                reply_markup=create_main_keyboard(user_id)
            )
    else:
        bot.send_message(message.chat.id, "❌ Ошибка при обновлении поля")

@bot.message_handler(content_types=['photo'])
def handle_photo(message: Message):
    """Обработка загруженного фото"""
    user_id = message.from_user.id
    
    if user_id not in user_states:
        return
    
    user_state = user_states[user_id]
    
    if isinstance(user_state, dict) and user_state.get('state') == UserState.WAITING_FOR_SONG_PHOTO:
        # Ожидаем фото для песни
        try:
            # Получаем фото с максимальным размером
            photo = message.photo[-1]
            file_info = bot.get_file(photo.file_id)
            
            # Скачиваем фото
            downloaded_file = bot.download_file(file_info.file_path)
            file_extension = file_info.file_path.split('.')[-1]
            image_path = os.path.join(MUSIC_FOLDER, f"image_{user_id}_{user_state['title'].replace(' ', '_')}.{file_extension}")
            
            with open(image_path, 'wb') as new_file:
                new_file.write(downloaded_file)
            
            # Определяем ссылки на платформы
            youtube_link = user_state.get('youtube_link')
            soundcloud_link = user_state.get('soundcloud_link')
            vk_link = user_state.get('vk_link')
            
            # Если была скачана по ссылке, определяем платформу
            if user_state.get('downloaded_url'):
                url = user_state['downloaded_url']
                if 'youtube.com' in url or 'youtu.be' in url:
                    youtube_link = url
                elif 'soundcloud.com' in url:
                    soundcloud_link = url
                elif 'vk.com' in url or 'vkontakte.ru' in url:
                    vk_link = url
            
            # Если обложка не была загружена, но есть thumbnail, скачиваем её
            if user_state.get('thumbnail') and not os.path.exists(image_path):
                try:
                    import urllib.request
                    image_ext = os.path.splitext(user_state['thumbnail'])[1] or '.jpg'
                    thumbnail_path = os.path.join(MUSIC_FOLDER, f"image_{user_id}_{user_state['title'].replace(' ', '_')[:30]}{image_ext}")
                    urllib.request.urlretrieve(user_state['thumbnail'], thumbnail_path)
                    image_path = thumbnail_path
                except Exception as e:
                    logger.warning(f"Не удалось скачать обложку: {e}")
            
            # Сохраняем песню в базу данных со всеми данными
            song_id = db.add_song(
                title=user_state['title'],
                artist=user_state['artist'],
                file_path=user_state['file_path'],
                lyrics=user_state.get('lyrics'),
                soundcloud_link=soundcloud_link,
                youtube_link=youtube_link,
                vk_link=vk_link,
                image_path=image_path,
                added_by=user_id
            )
            
            # Очищаем состояние пользователя
            del user_states[user_id]
            
            if is_admin(user_id):
                # Админы могут сразу одобрять песни
                db.approve_song(song_id)
                bot.send_message(
                    message.chat.id,
                    f"✅ Песня '{user_state['title']}' успешно добавлена и одобрена!",
                    reply_markup=create_main_keyboard(user_id)
                )
            else:
                bot.send_message(
                    message.chat.id,
                    f"✅ Песня '{user_state['title']}' успешно добавлена и отправлена на модерацию!\n"
                    "Мы уведомим вас когда песня будет одобрена.",
                    reply_markup=create_main_keyboard(user_id)
                )
                
        except Exception as e:
            logger.error(f"Ошибка при загрузке фото: {e}")
            bot.send_message(message.chat.id, "❌ Ошибка при загрузке фото. Попробуйте еще раз.")
    
    elif isinstance(user_state, dict) and user_state.get('state') == 'editing_photo':
        # Редактирование фото существующей песни
        try:
            song_id = user_state['song_id']
            song = db.get_song_by_id(song_id)
            
            if not song:
                bot.send_message(message.chat.id, "❌ Песня не найдена")
                del user_states[user_id]
                return
            
            # Получаем фото с максимальным размером
            photo = message.photo[-1]
            file_info = bot.get_file(photo.file_id)
            
            # Удаляем старое фото если оно есть
            old_image_path = song.get('image_path')
            if old_image_path and os.path.exists(old_image_path):
                os.remove(old_image_path)
            
            # Скачиваем новое фото
            downloaded_file = bot.download_file(file_info.file_path)
            file_extension = file_info.file_path.split('.')[-1]
            new_image_path = os.path.join(MUSIC_FOLDER, f"image_{song_id}_{song['title'].replace(' ', '_')}.{file_extension}")
            
            with open(new_image_path, 'wb') as new_file:
                new_file.write(downloaded_file)
            
            # Обновляем путь к фото в базе данных
            if db.update_song(song_id, image_path=new_image_path):
                bot.send_message(
                    message.chat.id,
                    f"✅ Фото успешно обновлено!\n\n"
                    f"🎵 **{song['title']}** - {song['artist']}",
                    reply_markup=create_main_keyboard(user_id),
                    parse_mode='Markdown'
                )
            else:
                bot.send_message(message.chat.id, "❌ Ошибка при обновлении фото")
            
            # Очищаем состояние
            del user_states[user_id]
            
        except Exception as e:
            logger.error(f"Ошибка при обновлении фото: {e}")
            bot.send_message(message.chat.id, "❌ Ошибка при обновлении фото. Попробуйте еще раз.")

def handle_add_artist_selection(call: CallbackQuery):
    """Обработка выбора исполнителя при добавлении песни"""
    user_id = call.from_user.id
    
    if user_id not in user_states:
        bot.answer_callback_query(call.id, "❌ Ошибка: состояние не найдено")
        return
    
    user_state = user_states[user_id]
    
    if not isinstance(user_state, dict) or user_state.get('state') != UserState.SELECTING_ARTISTS:
        bot.answer_callback_query(call.id, "❌ Ошибка: неверное состояние")
        return
    
    # Извлекаем имя исполнителя из callback_data
    artist = call.data.replace("add_artist_", "")
    selected_artists = user_state.get('selected_artists', [])
    
    # Переключаем состояние исполнителя (добавляем/удаляем)
    if artist in selected_artists:
        selected_artists.remove(artist)
        bot.answer_callback_query(call.id, f"❌ {artist} удален из списка")
    else:
        selected_artists.append(artist)
        bot.answer_callback_query(call.id, f"✅ {artist} добавлен в список")
    
    # Обновляем состояние
    user_states[user_id] = {
        'state': UserState.SELECTING_ARTISTS,
        'file_path': user_state['file_path'],
        'title': user_state['title'],
        'selected_artists': selected_artists
    }
    
    # Обновляем клавиатуру
    bot.edit_message_reply_markup(
        call.message.chat.id,
        call.message.message_id,
        reply_markup=create_add_song_artist_keyboard(selected_artists)
    )

def handle_finish_artists_selection(call: CallbackQuery):
    """Завершение выбора исполнителей и сохранение песни"""
    user_id = call.from_user.id
    
    if user_id not in user_states:
        bot.answer_callback_query(call.id, "❌ Ошибка: состояние не найдено")
        return
    
    user_state = user_states[user_id]
    
    if not isinstance(user_state, dict) or user_state.get('state') != UserState.SELECTING_ARTISTS:
        bot.answer_callback_query(call.id, "❌ Ошибка: неверное состояние")
        return
    
    selected_artists = user_state.get('selected_artists', [])
    
    if not selected_artists:
        bot.answer_callback_query(call.id, "❌ Выберите хотя бы одного исполнителя")
        return
    
    # Объединяем исполнителей в строку
    artists_string = ", ".join(selected_artists)
    
    try:
        # Определяем ссылки на платформы (если были скачаны по ссылке)
        youtube_link = None
        soundcloud_link = None
        vk_link = None
        
        if user_state.get('downloaded_url'):
            url = user_state['downloaded_url']
            if 'youtube.com' in url or 'youtu.be' in url:
                youtube_link = url
            elif 'soundcloud.com' in url:
                soundcloud_link = url
            elif 'vk.com' in url or 'vkontakte.ru' in url:
                vk_link = url
        
        # Скачиваем обложку если есть
        image_path = None
        if user_state.get('thumbnail'):
            try:
                import urllib.request
                image_ext = os.path.splitext(user_state['thumbnail'])[1] or '.jpg'
                image_path = os.path.join(MUSIC_FOLDER, f"image_{user_id}_{user_state['title'].replace(' ', '_')[:30]}{image_ext}")
                urllib.request.urlretrieve(user_state['thumbnail'], image_path)
            except Exception as e:
                logger.warning(f"Не удалось скачать обложку: {e}")
        
        # Сохраняем песню в базу данных
        song_id = db.add_song(
            title=user_state['title'],
            artist=artists_string,
            file_path=user_state['file_path'],
            lyrics=None,
            soundcloud_link=soundcloud_link,
            youtube_link=youtube_link,
            vk_link=vk_link,
            image_path=image_path,
            added_by=user_id
        )
        
        # Очищаем состояние пользователя
        del user_states[user_id]
        
        if song_id and song_id != -1:
            if is_admin(user_id):
                # Админы могут сразу одобрять песни
                db.approve_song(song_id)
                bot.edit_message_text(
                    f"✅ Песня '{user_state['title']}' успешно добавлена и одобрена!",
                    call.message.chat.id,
                    call.message.message_id,
                    reply_markup=create_main_keyboard(user_id)
                )
            else:
                bot.edit_message_text(
                    f"✅ Песня '{user_state['title']}' успешно добавлена и отправлена на модерацию!",
                    call.message.chat.id,
                    call.message.message_id,
                    reply_markup=create_main_keyboard(user_id)
                )
        else:
            bot.answer_callback_query(call.id, "❌ Ошибка при добавлении песни")
    except Exception as e:
        logger.error(f"Ошибка при сохранении песни: {e}")
        bot.answer_callback_query(call.id, f"❌ Ошибка: {str(e)}")

def handle_add_custom_artist(call: CallbackQuery):
    """Добавление кастомного исполнителя"""
    user_id = call.from_user.id
    
    if user_id not in user_states:
        bot.answer_callback_query(call.id, "❌ Ошибка: состояние не найдено")
        return
    
    user_state = user_states[user_id]
    
    if not isinstance(user_state, dict) or user_state.get('state') != UserState.SELECTING_ARTISTS:
        bot.answer_callback_query(call.id, "❌ Ошибка: неверное состояние")
        return
    
    # Переходим в состояние ожидания ввода кастомного исполнителя
    user_states[user_id] = {
        'state': UserState.WAITING_FOR_SONG_ARTIST,
        'file_path': user_state['file_path'],
        'title': user_state['title'],
        'selected_artists': user_state.get('selected_artists', [])
    }
    
    keyboard = InlineKeyboardMarkup().add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    bot.edit_message_text(
        "Введите имя исполнителя:",
        call.message.chat.id,
        call.message.message_id,
        reply_markup=keyboard
    )

def create_artist_select_keyboard(selected_ids: list = None) -> InlineKeyboardMarkup:
    """Клавиатура для выбора исполнителей из базы"""
    if selected_ids is None:
        selected_ids = []
    artists = db.get_all_artists()
    keyboard = InlineKeyboardMarkup(row_width=2)
    for artist_id, name in artists:
        if artist_id in selected_ids:
            keyboard.add(InlineKeyboardButton(f"✅ {name}", callback_data=f"select_artist_{artist_id}"))
        else:
            keyboard.add(InlineKeyboardButton(f"🎤 {name}", callback_data=f"select_artist_{artist_id}"))
    if selected_ids:
        keyboard.add(InlineKeyboardButton(f"✅ Готово ({len(selected_ids)} выбрано)", callback_data="finish_artist_select"))
    keyboard.add(InlineKeyboardButton("➕ Добавить исполнителя", callback_data="add_artist_from_select"))
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    return keyboard

def handle_select_artist(call: CallbackQuery):
    user_id = call.from_user.id
    if user_id not in user_states:
        bot.answer_callback_query(call.id, "❌ Ошибка: состояние не найдено")
        return
    user_state = user_states[user_id]
    if not isinstance(user_state, dict) or user_state.get('state') != 'selecting_artists_db':
        bot.answer_callback_query(call.id, "❌ Ошибка: неверное состояние")
        return
    artist_id = int(call.data.split('_')[2])
    selected = user_state.get('selected_artist_ids', [])
    if artist_id in selected:
        selected.remove(artist_id)
        bot.answer_callback_query(call.id, "❌ Исполнитель убран")
    else:
        selected.append(artist_id)
        bot.answer_callback_query(call.id, "✅ Исполнитель выбран")
    user_states[user_id]['selected_artist_ids'] = selected
    bot.edit_message_reply_markup(
        call.message.chat.id,
        call.message.message_id,
        reply_markup=create_artist_select_keyboard(selected)
    )

def handle_finish_artist_select(call: CallbackQuery):
    user_id = call.from_user.id
    if user_id not in user_states:
        bot.answer_callback_query(call.id, "❌ Ошибка: состояние не найдено")
        return
    user_state = user_states[user_id]
    if not isinstance(user_state, dict) or user_state.get('state') != 'selecting_artists_db':
        bot.answer_callback_query(call.id, "❌ Ошибка: неверное состояние")
        return
    selected = user_state.get('selected_artist_ids', [])
    if not selected:
        bot.answer_callback_query(call.id, "❌ Выберите хотя бы одного исполнителя")
        return
    # Сохраняем id исполнителей и переходим к следующему шагу
    user_states[user_id] = {
        'state': UserState.WAITING_FOR_SONG_LYRICS,
        'file_path': user_state['file_path'],
        'title': user_state['title'],
        'artist_ids': selected
    }
    names = [db.get_artist_by_id(aid) for aid in selected]
    bot.edit_message_text(
        f"✅ Исполнители сохранены: **{', '.join(names)}**\n\nТеперь отправьте текст песни (или нажмите /skip для пропуска):",
        call.message.chat.id,
        call.message.message_id,
        parse_mode='Markdown'
    )

def handle_add_artist_from_select(call: CallbackQuery):
    user_id = call.from_user.id
    if user_id not in user_states:
        bot.answer_callback_query(call.id, "❌ Ошибка: состояние не найдено")
        return
    user_state = user_states[user_id]
    if not isinstance(user_state, dict) or user_state.get('state') != 'selecting_artists_db':
        bot.answer_callback_query(call.id, "❌ Ошибка: неверное состояние")
        return
    # Переходим в состояние добавления исполнителя
    user_states[user_id] = {
        'state': 'adding_artist_from_select',
        'file_path': user_state['file_path'],
        'title': user_state['title'],
        'selected_artist_ids': user_state.get('selected_artist_ids', [])
    }
    
    keyboard = InlineKeyboardMarkup().add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    bot.edit_message_text(
        "Введите имя нового исполнителя:",
        call.message.chat.id,
        call.message.message_id,
        reply_markup=keyboard
    )

def send_search_results_with_photos(message_or_call, results: List[Dict], query: str = "", artist: str = "", search_type: str = ""):
    """Отправка результатов поиска с пагинацией"""
    if not results:
        return
    
    is_callback = hasattr(message_or_call, 'message')
    
    if is_callback:
        user_id = message_or_call.from_user.id
        chat_id = message_or_call.message.chat.id
        message_id = message_or_call.message.message_id
    else:
        user_id = message_or_call.from_user.id
        chat_id = message_or_call.chat.id
        message_id = None
    
    back_callback = "search_by_artist" if artist else "search"
    
    search_sessions[user_id] = {
        'results': results,
        'query': query,
        'artist': artist,
        'search_type': search_type,
        'per_page': 5,
        'page': 1,
        'chat_id': chat_id,
        'message_id': message_id,
        'back_callback': back_callback
    }
    
    text, keyboard = build_search_results_ui(search_sessions[user_id])
    
    try:
        if is_callback:
            search_sessions[user_id]['message_id'] = message_id
            bot.edit_message_text(
                text,
                chat_id,
                message_id,
                reply_markup=keyboard,
                parse_mode='Markdown',
                disable_web_page_preview=True
            )
        else:
            sent_message = bot.send_message(
                chat_id,
                text,
                reply_markup=keyboard,
                parse_mode='Markdown',
                disable_web_page_preview=True
            )
            search_sessions[user_id]['message_id'] = sent_message.message_id
    except Exception as e:
        logging.error(f"Ошибка при отправке результатов поиска: {e}")
        try:
            sent_message = bot.send_message(
                chat_id,
                text,
                reply_markup=keyboard,
                parse_mode='Markdown',
                disable_web_page_preview=True
            )
            search_sessions[user_id]['message_id'] = sent_message.message_id
        except Exception as err:
            logging.error(f"Не удалось отправить сообщение с результатами поиска: {err}")

def build_search_results_ui(session: Dict) -> (str, InlineKeyboardMarkup):
    """Формирование текста и клавиатуры для пагинированных результатов поиска"""
    results = session.get('results', [])
    per_page = session.get('per_page', 5)
    total = len(results)
    total_pages = max(1, (total + per_page - 1) // per_page)
    
    page = session.get('page', 1)
    if page < 1:
        page = 1
    if page > total_pages:
        page = total_pages
    session['page'] = page
    
    start_index = (page - 1) * per_page
    page_results = results[start_index:start_index + per_page]
    
    if session.get('artist'):
        header = f"🎤 Песни исполнителя **{session['artist']}**:\n\n"
    elif session.get('search_type'):
        query_display = session.get('query', '')
        header = f"🔍 Результаты поиска по {session['search_type']} '{query_display}':\n\n"
    else:
        header = "🔍 Результаты поиска:\n\n"
    
    header += f"Страница {page}/{total_pages}\n\n"
    text = header
    
    keyboard = InlineKeyboardMarkup(row_width=1)
    for idx, song in enumerate(page_results, start=start_index + 1):
        text += f"{idx}. **{song['title']}** - {song['artist']}\n"
        keyboard.add(InlineKeyboardButton(
            f"🎵 {song['title']} - {song['artist']}",
            callback_data=f"song_{song['id']}"
        ))
    
    if total_pages > 1:
        keyboard.row_width = 5
        page_window = 5
        if total_pages <= page_window:
            start_page = 1
            end_page = total_pages
        else:
            start_page = page - page_window // 2
            if start_page < 1:
                start_page = 1
            end_page = start_page + page_window - 1
            if end_page > total_pages:
                end_page = total_pages
                start_page = end_page - page_window + 1
        page_buttons = []
        for p in range(start_page, end_page + 1):
            label = f"[{p}]" if p == page else str(p)
            page_buttons.append(InlineKeyboardButton(label, callback_data=f"search_results_page_{p}"))
        keyboard.add(*page_buttons)
        keyboard.row_width = 1
    
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data=session.get('back_callback', "search")))
    keyboard.add(InlineKeyboardButton("🏠 Главное меню", callback_data="main_menu"))
    return text, keyboard

def handle_search_results_page(call: CallbackQuery, page: int):
    """Переход на указанную страницу результатов поиска"""
    user_id = call.from_user.id
    session = search_sessions.get(user_id)
    
    if not session:
        bot.answer_callback_query(call.id, "❌ Результаты устарели. Повторите поиск.")
        return
    
    total = len(session.get('results', []))
    per_page = session.get('per_page', 5)
    total_pages = max(1, (total + per_page - 1) // per_page)
    
    if page < 1 or page > total_pages:
        bot.answer_callback_query(call.id, "❌ Такой страницы нет")
        return
    
    session['page'] = page
    session['message_id'] = call.message.message_id
    session['chat_id'] = call.message.chat.id
    text, keyboard = build_search_results_ui(session)
    
    try:
        bot.edit_message_text(
            text,
            session['chat_id'],
            session.get('message_id', call.message.message_id),
            reply_markup=keyboard,
            parse_mode='Markdown',
            disable_web_page_preview=True
        )
    except ApiTelegramException as e:
        if "message is not modified" not in str(e):
            raise
    bot.answer_callback_query(call.id)

def handle_go_back(call: CallbackQuery):
    """Обработка кнопки 'Назад' - возврат на предыдущую страницу"""
    user_id = call.from_user.id
    
    try:
        # Сбрасываем состояния, если требуется
        user_state = user_states.get(user_id)
        if isinstance(user_state, dict) and user_state.get('state') == 'admin_adding_artist':
            user_states.pop(user_id, None)
        
        # Получаем предыдущую страницу из истории
        previous_page, data = get_previous_page(user_id)
        
        if previous_page is None:
            # Если нет истории, возвращаемся в главное меню
            handle_main_menu(call)
            return
        
        # Возвращаемся на предыдущую страницу
        if previous_page == "main_menu":
            handle_main_menu(call)
        elif previous_page == "search":
            handle_search_menu(call)
        elif previous_page == "admin_panel":
            handle_admin_panel(call)
        elif previous_page == "admin_moderation":
            if is_admin(user_id):
                handle_admin_moderation(call, db, bot)
            else:
                bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
        elif previous_page == "admin_all_songs":
            if is_admin(user_id):
                page = admin_song_pages.get(user_id, 1)
                handle_admin_all_songs(call, db, bot, add_to_navigation_history, page=page, add_history=False)
            else:
                bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
        elif previous_page == "admin_artists":
            if is_admin(user_id):
                handle_admin_artists(call, db, bot)
            else:
                bot.answer_callback_query(call.id, "❌ У вас нет прав для этого действия")
        elif previous_page == "edit_song":
            # Возвращаемся к редактированию песни
            if data and 'song_id' in data:
                song_id = data['song_id']
                handle_edit_song(call, db, bot)
            else:
                handle_main_menu(call)
        else:
            # Если неизвестная страница, возвращаемся в главное меню
            handle_main_menu(call)
    except ApiTelegramException as e:
        if "message is not modified" in str(e):
            # Сообщение уже такое же, просто отвечаем на callback
            bot.answer_callback_query(call.id)
        else:
            logging.error(f"Ошибка при обработке кнопки 'Назад': {e}")
            bot.answer_callback_query(call.id, "❌ Произошла ошибка")

if __name__ == "__main__":
    logger.info("Бот запущен")
    try:
        bot.polling(none_stop=True)
    except Exception as e:
        logger.error(f"Ошибка при запуске бота: {e}")

#!/usr/bin/env python3
"""
Скрипт для инициализации базы данных с примерами песен
"""

import sqlite3
import os

# Импорт конфигурации
try:
    from config_local import *
except ImportError:
    from config import *

def init_database():
    """Инициализация базы данных с примерами песен"""
    # Создаем папку для музыки если её нет
    if not os.path.exists(MUSIC_FOLDER):
        os.makedirs(MUSIC_FOLDER)
    
    with sqlite3.connect(DATABASE_PATH) as conn:
        cursor = conn.cursor()
        
        # Создаем таблицы
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS songs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                artist TEXT,
                file_path TEXT NOT NULL,
                lyrics TEXT,
                image_path TEXT,
                spotify_link TEXT,
                youtube_link TEXT,
                apple_music_link TEXT,
                added_by INTEGER,
                added_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_approved BOOLEAN DEFAULT 0
            )
        ''')
        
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
        
        # Добавляем тестового администратора
        cursor.execute('''
            INSERT OR REPLACE INTO users (id, username, first_name, is_admin)
            VALUES (?, ?, ?, ?)
        ''', (1, 'admin', 'Администратор', True))
        
        # Создаем тестовые файлы и добавляем песни
        sample_songs = [
            {
                'title': 'Город Калуга',
                'artist': 'Молодой Калуга',
                'lyrics': 'В городе Калуга я родился и вырос\nЗдесь мои друзья и здесь мой дом\nКалуга - это город мой родной\nЗдесь я счастлив и свободен'
            },
            {
                'title': 'Новый день',
                'artist': 'Молодой Калуга', 
                'lyrics': 'Новый день наступает\nСолнце светит ярко\nЯ иду по улице\nС улыбкой на лице'
            },
            {
                'title': 'Ритм жизни',
                'artist': 'Джон Гарик',
                'lyrics': 'Ритм жизни не останавливается\nМузыка звучит в моей душе\nКаждый день новый вызов\nИ я готов к нему'
            },
            {
                'title': 'Электронный мир',
                'artist': 'TRXSTR',
                'lyrics': 'В электронном мире мы живем\nЦифры и коды окружают нас\nНо музыка остается живой\nИ соединяет наши сердца'
            },
            {
                'title': 'Ночной город',
                'artist': 'TRXSTR',
                'lyrics': 'Ночной город светится огнями\nНеоновые вывески горят\nЯ иду по улицам пустым\nИ слушаю музыку в наушниках'
            }
        ]
        
        for i, song in enumerate(sample_songs):
            # Создаем тестовый файл
            file_path = os.path.join(MUSIC_FOLDER, f"sample_song_{i+1}.mp3")
            with open(file_path, 'w') as f:
                f.write(f"Тестовый файл для песни: {song['title']}")
            
            # Добавляем песню в базу данных
            cursor.execute('''
                INSERT INTO songs (title, artist, file_path, lyrics, added_by, is_approved)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (song['title'], song['artist'], file_path, song['lyrics'], 1, True))
        
        conn.commit()
        
        print("✅ База данных инициализирована успешно!")
        print(f"📁 База данных: {DATABASE_PATH}")
        print(f"🎵 Добавлено примеров песен: {len(sample_songs)}")
        print("👤 Добавлен тестовый администратор (ID: 1)")

if __name__ == "__main__":
    init_database() 
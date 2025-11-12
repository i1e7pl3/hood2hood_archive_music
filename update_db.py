import sqlite3
import os

def update_database():
    """Обновление базы данных"""
    db_path = 'songs.db'
    
    if not os.path.exists(db_path):
        print("База данных не найдена!")
        return
    
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        
        # Проверяем существующие колонки в таблице songs
        cursor.execute("PRAGMA table_info(songs)")
        columns = [column[1] for column in cursor.fetchall()]
        
        print(f"Существующие колонки: {columns}")
        
        # Добавляем недостающие колонки
        if 'image_path' not in columns:
            print("Добавляем колонку image_path...")
            cursor.execute("ALTER TABLE songs ADD COLUMN image_path TEXT")
        
        if 'soundcloud_link' not in columns:
            print("Добавляем колонку soundcloud_link...")
            cursor.execute("ALTER TABLE songs ADD COLUMN soundcloud_link TEXT")
        
        if 'youtube_link' not in columns:
            print("Добавляем колонку youtube_link...")
            cursor.execute("ALTER TABLE songs ADD COLUMN youtube_link TEXT")
        
        if 'vk_link' not in columns:
            print("Добавляем колонку vk_link...")
            cursor.execute("ALTER TABLE songs ADD COLUMN vk_link TEXT")
        
        # Проверяем таблицу artists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='artists'")
        if not cursor.fetchone():
            print("Создаем таблицу artists...")
            cursor.execute('''
                CREATE TABLE artists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL
                )
            ''')
        
        conn.commit()
        print("База данных успешно обновлена!")

if __name__ == "__main__":
    update_database() 
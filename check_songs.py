import sqlite3
import os

# Путь к базе данных
DATABASE_PATH = 'songs.db'

def check_songs():
    """Проверка песен в базе данных"""
    if not os.path.exists(DATABASE_PATH):
        print("База данных не найдена!")
        return
    
    with sqlite3.connect(DATABASE_PATH) as conn:
        cursor = conn.cursor()
        
        # Проверяем все песни с названием "травма" (в любом регистре)
        cursor.execute('''
            SELECT id, title, artist, is_approved
            FROM songs 
            WHERE title COLLATE NOCASE LIKE '%травма%'
            ORDER BY title COLLATE NOCASE
        ''')
        
        songs = cursor.fetchall()
        print(f"Найдено песен с 'травма': {len(songs)}")
        
        for song in songs:
            print(f"ID: {song[0]}, Название: '{song[1]}', Исполнитель: '{song[2]}', Одобрена: {song[3]}")
        
        print("=" * 50)
        
        # Проверяем поиск с разными вариантами регистра
        test_queries = ["травма", "ТРАВМА", "Травма", "ТРавма"]
        
        for query in test_queries:
            cursor.execute('''
                SELECT id, title, artist
                FROM songs 
                WHERE title COLLATE NOCASE LIKE ?
                ORDER BY title COLLATE NOCASE
            ''', (f'%{query}%',))
            
            results = cursor.fetchall()
            print(f"Поиск '{query}': найдено {len(results)} песен")
            for result in results:
                print(f"  - ID: {result[0]}, Название: '{result[1]}', Исполнитель: '{result[2]}'")
        
        print("=" * 50)
        
        # Показываем все песни в базе
        cursor.execute('''
            SELECT id, title, artist, is_approved
            FROM songs 
            ORDER BY title COLLATE NOCASE
        ''')
        
        all_songs = cursor.fetchall()
        print(f"Всего песен в базе: {len(all_songs)}")
        
        for song in all_songs:
            print(f"ID: {song[0]}, Название: '{song[1]}', Исполнитель: '{song[2]}', Одобрена: {song[3]}")

if __name__ == "__main__":
    check_songs() 
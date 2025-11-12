import sqlite3
import os

def check_database():
    """Проверка базы данных"""
    db_path = 'songs.db'
    
    if not os.path.exists(db_path):
        print("❌ База данных не найдена!")
        return False
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Проверяем таблицы
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cursor.fetchall()
    print(f"📋 Найденные таблицы: {[table[0] for table in tables]}")
    
    # Проверяем песни
    try:
        cursor.execute('SELECT id, title, artist, is_approved FROM songs')
        songs = cursor.fetchall()
        print(f"\n🎵 Всего песен: {len(songs)}")
        for song in songs:
            print(f"ID: {song[0]}, Title: {song[1]}, Artist: {song[2]}, Approved: {song[3]}")
    except sqlite3.OperationalError as e:
        print(f"❌ Ошибка при чтении песен: {e}")
    
    # Проверяем исполнителей
    try:
        cursor.execute('SELECT id, name FROM artists')
        artists = cursor.fetchall()
        print(f"\n🎤 Всего исполнителей: {len(artists)}")
        for artist in artists:
            print(f"ID: {artist[0]}, Name: {artist[1]}")
    except sqlite3.OperationalError as e:
        print(f"❌ Ошибка при чтении исполнителей: {e}")
    
    conn.close()
    return True

def add_test_data():
    """Добавление тестовых данных"""
    db_path = 'songs.db'
    
    if not os.path.exists(db_path):
        print("❌ База данных не найдена! Сначала запустите init_db.py")
        return
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Добавляем тестовых исполнителей
    test_artists = [
        ("Джон Гарик",),
        ("Молодой Калуга",),
        ("TRXSTR",)
    ]
    
    for artist in test_artists:
        try:
            cursor.execute('INSERT OR IGNORE INTO artists (name) VALUES (?)', artist)
            print(f"✅ Добавлен исполнитель: {artist[0]}")
        except Exception as e:
            print(f"❌ Ошибка при добавлении исполнителя {artist[0]}: {e}")
    
    # Добавляем тестовые песни
    test_songs = [
        ("Тестовая песня 1", "Джон Гарик", "test_file_1.mp3", "Текст песни 1", 1),
        ("Тестовая песня 2", "Молодой Калуга", "test_file_2.mp3", "Текст песни 2", 1),
        ("Тестовая песня 3", "TRXSTR", "test_file_3.mp3", "Текст песни 3", 1),
        ("Еще одна песня", "Джон Гарик", "test_file_4.mp3", "Текст песни 4", 1),
    ]
    
    for song in test_songs:
        try:
            cursor.execute('''
                INSERT INTO songs (title, artist, file_path, lyrics, is_approved)
                VALUES (?, ?, ?, ?, ?)
            ''', song)
            print(f"✅ Добавлена песня: {song[0]} - {song[1]}")
        except Exception as e:
            print(f"❌ Ошибка при добавлении песни {song[0]}: {e}")
    
    conn.commit()
    conn.close()
    print("\n✅ Тестовые данные добавлены!")

if __name__ == "__main__":
    print("🔍 Проверка базы данных...")
    if check_database():
        print("\n📝 Добавить тестовые данные? (y/n): ", end="")
        response = input().lower()
        if response == 'y':
            add_test_data()
    else:
        print("❌ База данных не найдена! Запустите init_db.py для инициализации") 
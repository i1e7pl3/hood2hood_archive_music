"""
Функции админ-панели для Telegram-бота
"""

from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from telebot.apihelper import ApiTelegramException
import os
import logging

ADMIN_SONGS_PER_PAGE = 5
admin_song_pages = {}

def handle_admin_moderation(call, db, bot):
    """Показать список песен ожидающих модерации"""
    user_id = call.from_user.id
    
    # Добавляем в историю навигации
    if 'add_to_navigation_history' in globals():
        add_to_navigation_history(user_id, "admin_panel")
    
    pending_songs = db.get_pending_songs()
    
    if not pending_songs:
        text = "✅ Нет песен ожидающих модерации"
        keyboard = InlineKeyboardMarkup().add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    else:
        text = "📝 Песни ожидающие модерации:\n\n"
        keyboard = InlineKeyboardMarkup(row_width=2)
        
        for song in pending_songs:
            username = song['username'] or f"ID: {song['added_by']}"
            text += f"🎵 **{song['title']}** - {song['artist']}\n"
            text += f"👤 Добавил: {username}\n\n"
            
            keyboard.add(
                InlineKeyboardButton(f"✅ Одобрить", callback_data=f"approve_{song['id']}"),
                InlineKeyboardButton(f"❌ Отклонить", callback_data=f"reject_{song['id']}")
            )
        
        keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    
    bot.edit_message_text(
        text,
        call.message.chat.id,
        call.message.message_id,
        reply_markup=keyboard,
        parse_mode='Markdown'
    )

def handle_admin_all_songs(call, db, bot, add_to_navigation_history=None, page: int = 1, add_history: bool = True):
    """Показать список всех песен с пагинацией"""
    user_id = call.from_user.id
    
    if add_to_navigation_history and add_history:
        add_to_navigation_history(user_id, "admin_panel")
    
    try:
        all_songs = db.get_all_songs()
        total_songs = len(all_songs)
        
        if total_songs == 0:
            admin_song_pages[user_id] = 1
            text = "📊 Нет песен в базе данных"
            keyboard = InlineKeyboardMarkup().add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
        else:
            total_pages = max(1, (total_songs + ADMIN_SONGS_PER_PAGE - 1) // ADMIN_SONGS_PER_PAGE)
            page = max(1, min(page, total_pages))
            admin_song_pages[user_id] = page
            
            start_index = (page - 1) * ADMIN_SONGS_PER_PAGE
            songs_page = all_songs[start_index:start_index + ADMIN_SONGS_PER_PAGE]
            
            text = f"📊 Все песни в базе данных (стр. {page}/{total_pages}):\n\n"
            keyboard = InlineKeyboardMarkup(row_width=2)
            
            for idx, song in enumerate(songs_page, start=start_index + 1):
                status = "✅" if song['is_approved'] else "⏳"
                username = song.get('username') or (f"ID: {song.get('added_by')}" if song.get('added_by') else "Неизвестно")
                title_display = song['title'][:40]
                artist_display = song['artist'][:40] if song.get('artist') else "Неизвестно"
                
                text += f"{idx}. {status} **{title_display}** - {artist_display}\n"
                text += f"👤 Добавил: {username}\n\n"
                
                button_title = song['title'][:12] if len(song['title']) > 12 else song['title']
                keyboard.add(
                    InlineKeyboardButton(f"✏️ {button_title}", callback_data=f"edit_{song['id']}"),
                    InlineKeyboardButton(f"🗑️ {button_title}", callback_data=f"delete_{song['id']}")
                )
            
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
                    page_buttons.append(InlineKeyboardButton(label, callback_data=f"admin_all_songs_page_{p}"))
                keyboard.add(*page_buttons)
                keyboard.row_width = 2
            
            keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
        
        try:
            bot.edit_message_text(
                text,
                call.message.chat.id,
                call.message.message_id,
                reply_markup=keyboard,
                parse_mode='Markdown'
            )
            bot.answer_callback_query(call.id)
        except ApiTelegramException as e:
            if "message is not modified" in str(e):
                bot.answer_callback_query(call.id)
            else:
                raise
    except Exception as e:
        logging.error(f"Ошибка в handle_admin_all_songs: {e}")
        bot.answer_callback_query(call.id, f"❌ Ошибка: {str(e)}")

def handle_admin_add_song(call: CallbackQuery, bot, user_states):
    """Обработка добавления песни админом"""
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("📁 Загрузить файл", callback_data="admin_add_file"),
        InlineKeyboardButton("🔗 Скачать по ссылке", callback_data="admin_add_url")
    )
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="admin_panel"))
    
    try:
        bot.edit_message_text(
            "➕ Добавление песни администратором\n\n"
            "Выберите способ добавления:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=keyboard
        )
    except ApiTelegramException as e:
        if "message is not modified" in str(e):
            # Сообщение уже такое же, просто отвечаем на callback
            bot.answer_callback_query(call.id)
        else:
            raise

def handle_admin_stats(call: CallbackQuery, db, bot):
    """Обработка статистики"""
    all_songs = db.get_all_songs()
    pending_songs = db.get_pending_songs()
    
    approved_count = len([s for s in all_songs if s['is_approved']])
    pending_count = len(pending_songs)
    total_count = len(all_songs)
    
    text = f"""
📈 Статистика бота

📊 Общая статистика:
• Всего песен: {total_count}
• Одобрено: {approved_count}
• Ожидает модерации: {pending_count}

📅 Последние добавления:
"""
    
    # Показываем последние 5 песен
    for song in all_songs[:5]:
        status = "✅" if song['is_approved'] else "⏳"
        text += f"• {status} {song['title']} - {song['artist']}\n"
    
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="admin_panel"))
    
    bot.edit_message_text(
        text,
        call.message.chat.id,
        call.message.message_id,
        reply_markup=keyboard,
        parse_mode='Markdown'
    )

def handle_edit_song(call: CallbackQuery, db, bot):
    """Обработка редактирования песни"""
    try:
        song_id = int(call.data.split("_")[1])
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "❌ Неверный ID песни")
        return
    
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
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="admin_all_songs"))
    
    bot.edit_message_text(
        text,
        call.message.chat.id,
        call.message.message_id,
        reply_markup=keyboard,
        parse_mode='Markdown'
    )

def handle_delete_song(call: CallbackQuery, db, bot):
    """Обработка удаления песни"""
    try:
        song_id = int(call.data.split("_")[1])
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "❌ Неверный ID песни")
        return
    
    song = db.get_song_by_id(song_id)
    
    if not song:
        bot.answer_callback_query(call.id, "❌ Песня не найдена")
        return
    
    user_id = call.from_user.id
    
    if db.delete_song(song_id):
        bot.answer_callback_query(call.id, f"✅ Песня '{song['title']}' удалена")
        # Обновляем список песен
        current_page = admin_song_pages.get(user_id, 1)
        handle_admin_all_songs(call, db, bot, add_to_navigation_history=None, page=current_page, add_history=False)
    else:
        bot.answer_callback_query(call.id, "❌ Ошибка при удалении песни")

def create_admin_back_keyboard() -> InlineKeyboardMarkup:
    """Создание клавиатуры с кнопкой назад для админ-панели"""
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="admin_panel"))
    return keyboard

def handle_admin_artists(call, db, bot):
    """Показать список исполнителей и кнопки для управления ими"""
    user_id = call.from_user.id
    
    # Добавляем в историю навигации
    if 'add_to_navigation_history' in globals():
        add_to_navigation_history(user_id, "admin_panel")
    
    text, keyboard = build_admin_artists_view(db)
    try:
        bot.edit_message_text(
            text,
            call.message.chat.id,
            call.message.message_id,
            reply_markup=keyboard
        )
    except ApiTelegramException as e:
        if "message is not modified" not in str(e):
            raise

def handle_delete_artist(call, db, bot):
    """Удаление исполнителя"""
    try:
        artist_id = int(call.data.split('_')[2])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка id исполнителя")
        return
    if db.delete_artist(artist_id):
        bot.answer_callback_query(call.id, "✅ Исполнитель удалён")
    else:
        bot.answer_callback_query(call.id, "❌ Не удалось удалить исполнителя")
    
    text, keyboard = build_admin_artists_view(db)
    try:
        bot.edit_message_text(
            text,
            call.message.chat.id,
            call.message.message_id,
            reply_markup=keyboard
        )
    except ApiTelegramException as e:
        if "message is not modified" not in str(e):
            raise

def build_admin_artists_view(db):
    """Формирует текст и клавиатуру для списка исполнителей"""
    artists = db.get_all_artists()
    
    text = '🎤 Список исполнителей:\n\n'
    if not artists:
        text += 'Нет исполнителей.'
    else:
        for i, (artist_id, name) in enumerate(artists, 1):
            text += f"{i}. {name}\n"
    
    keyboard = InlineKeyboardMarkup(row_width=1)
    for artist_id, name in artists:
        keyboard.add(
            InlineKeyboardButton(f"❌ Удалить {name}", callback_data=f"delete_artist_{artist_id}")
        )
    
    keyboard.add(InlineKeyboardButton("➕ Добавить исполнителя", callback_data="admin_add_artist"))
    keyboard.add(InlineKeyboardButton("⬅️ Назад", callback_data="go_back"))
    return text, keyboard

def handle_admin_add_artist_prompt(call, bot):
    """Показ запроса на добавление нового исполнителя"""
    user_id = call.from_user.id
    
    if 'add_to_navigation_history' in globals():
        add_to_navigation_history(user_id, "admin_artists")
    
    keyboard = InlineKeyboardMarkup().add(InlineKeyboardButton("⬅️ Назад", callback_data="admin_artists"))
    try:
        bot.edit_message_text(
            "Введите имя нового исполнителя:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=keyboard
        )
    except ApiTelegramException as e:
        if "message is not modified" not in str(e):
            raise
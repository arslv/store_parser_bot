import aiosqlite
import asyncio
from datetime import datetime
from typing import List, Optional, Dict, Any
from config import DATABASE_PATH, UserRole


class DatabaseManager:
    def __init__(self, db_path: str = DATABASE_PATH):
        self.db_path = db_path

    async def init_database(self):
        """Инициализация базы данных и создание таблиц"""
        async with aiosqlite.connect(self.db_path) as db:
            # Таблица пользователей
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    telegram_id INTEGER UNIQUE NOT NULL,
                    username TEXT,
                    full_name TEXT,
                    role TEXT DEFAULT 'user',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Таблица ссылок на приложения
            await db.execute("""
                CREATE TABLE IF NOT EXISTS app_links (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    link TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    company TEXT,
                    geo TEXT,
                    topic TEXT,
                    provider TEXT,
                    is_banned BOOLEAN DEFAULT FALSE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    created_by INTEGER,
                    last_checked TIMESTAMP,
                    FOREIGN KEY (created_by) REFERENCES users (telegram_id)
                )
            """)

            await db.commit()

    async def add_user(self, telegram_id: int, username: str = None,
                       full_name: str = None, role: str = UserRole.USER) -> bool:
        """Добавление нового пользователя"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    "INSERT OR IGNORE INTO users (telegram_id, username, full_name, role) VALUES (?, ?, ?, ?)",
                    (telegram_id, username, full_name, role)
                )
                await db.commit()
                return True
        except Exception as e:
            print(f"Ошибка добавления пользователя: {e}")
            return False

    async def get_user_role(self, telegram_id: int) -> Optional[str]:
        """Получение роли пользователя"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute(
                    "SELECT role FROM users WHERE telegram_id = ?", (telegram_id,)
                )
                result = await cursor.fetchone()
                return result[0] if result else None
        except Exception as e:
            print(f"Ошибка получения роли пользователя: {e}")
            return None

    async def update_user_role(self, telegram_id: int, new_role: str) -> bool:
        """Обновление роли пользователя"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    "UPDATE users SET role = ? WHERE telegram_id = ?",
                    (new_role, telegram_id)
                )
                await db.commit()
                return True
        except Exception as e:
            print(f"Ошибка обновления роли пользователя: {e}")
            return False

    async def add_app_link(self, link: str, name: str, created_by: int,
                           company: str = None, geo: str = None,
                           topic: str = None, provider: str = None) -> bool:
        """Добавление ссылки на приложение"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("""
                    INSERT INTO app_links 
                    (link, name, company, geo, topic, provider, created_by) 
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (link, name, company, geo, topic, provider, created_by))
                await db.commit()
                return True
        except Exception as e:
            print(f"Ошибка добавления ссылки: {e}")
            return False

    async def remove_app_link(self, link: str) -> bool:
        """Удаление ссылки на приложение"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("DELETE FROM app_links WHERE link = ?", (link,))
                await db.commit()
                return cursor.rowcount > 0
        except Exception as e:
            print(f"Ошибка удаления ссылки: {e}")
            return False

    async def remove_app_link_by_id(self, app_id: int) -> bool:
        """Удаление ссылки на приложение по ID"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("DELETE FROM app_links WHERE id = ?", (app_id,))
                await db.commit()
                return cursor.rowcount > 0
        except Exception as e:
            print(f"Ошибка удаления ссылки по ID: {e}")
            return False

    async def get_all_app_links(self) -> List[Dict[str, Any]]:
        """Получение всех ссылок на приложения"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("""
                    SELECT id, link, name, company, geo, topic, provider, 
                           is_banned, created_at, last_checked
                    FROM app_links 
                    ORDER BY created_at DESC
                """)
                results = await cursor.fetchall()

                columns = [description[0] for description in cursor.description]
                return [dict(zip(columns, row)) for row in results]
        except Exception as e:
            print(f"Ошибка получения ссылок: {e}")
            return []

    async def get_active_links(self) -> List[Dict[str, Any]]:
        """Получение всех активных (не забаненных) ссылок"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("""
                    SELECT id, link, name, company, geo, topic, provider
                    FROM app_links 
                    WHERE is_banned = FALSE
                    ORDER BY created_at DESC
                """)
                results = await cursor.fetchall()

                columns = [description[0] for description in cursor.description]
                return [dict(zip(columns, row)) for row in results]
        except Exception as e:
            print(f"Ошибка получения активных ссылок: {e}")
            return []

    async def update_link_status(self, link: str, is_banned: bool) -> bool:
        """Обновление статуса ссылки (забанена или нет)"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("""
                    UPDATE app_links 
                    SET is_banned = ?, last_checked = CURRENT_TIMESTAMP 
                    WHERE link = ?
                """, (is_banned, link))
                await db.commit()
                return True
        except Exception as e:
            print(f"Ошибка обновления статуса ссылки: {e}")
            return False

    async def get_all_users(self) -> List[int]:
        """Получение всех пользователей для рассылки уведомлений"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("SELECT telegram_id FROM users")
                results = await cursor.fetchall()
                return [row[0] for row in results]
        except Exception as e:
            print(f"Ошибка получения пользователей: {e}")
            return []

    async def update_last_checked(self, link: str) -> bool:
        """Обновление времени последней проверки ссылки"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("""
                    UPDATE app_links 
                    SET last_checked = CURRENT_TIMESTAMP 
                    WHERE link = ?
                """, (link,))
                await db.commit()
                return True
        except Exception as e:
            print(f"Ошибка обновления времени проверки: {e}")
            return False
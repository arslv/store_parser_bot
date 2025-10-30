import asyncio
import aiosqlite
from aiogram import Bot
from aiogram.types import BotCommand, BotCommandScopeDefault, BotCommandScopeChat
from database import DatabaseManager
from config import UserRole


class BotCommandsManager:
    """Менеджер команд бота для разных ролей"""

    def __init__(self, bot: Bot, db: DatabaseManager):
        self.bot = bot
        self.db = db

    @staticmethod
    def get_user_commands():
        """Команды для обычных пользователей"""
        return [
            BotCommand(command="start", description="🚀 Запустить бота и посмотреть информацию"),
        ]

    @staticmethod
    def get_admin_commands():
        """Команды для администраторов"""
        return [
            BotCommand(command="start", description="🚀 Запустить бота и посмотреть информацию"),
            BotCommand(command="add_link", description="📎 Добавить ссылку на приложение"),
            BotCommand(command="remove_link", description="🗑 Удалить приложения по номерам"),
            BotCommand(command="show_all", description="📱 Показать все добавленные приложения"),
            BotCommand(command="check_now", description="🔍 Принудительная проверка всех ссылок"),
            BotCommand(command="cancel", description="❌ Отменить текущую операцию"),
        ]

    @staticmethod
    def get_owner_commands():
        """Команды для владельца"""
        return [
            BotCommand(command="start", description="🚀 Запустить бота и посмотреть информацию"),
            BotCommand(command="add_link", description="📎 Добавить ссылку на приложение"),
            BotCommand(command="remove_link", description="🗑 Удалить приложения по номерам"),
            BotCommand(command="show_all", description="📱 Показать все добавленные приложения"),
            BotCommand(command="check_now", description="🔍 Принудительная проверка всех ссылок"),
            BotCommand(command="promote_admin", description="👑 Назначить администратора"),
            BotCommand(command="cancel", description="❌ Отменить текущую операцию"),
        ]

    async def set_default_commands(self):
        """Установка команд по умолчанию для всех пользователей"""
        await self.bot.set_my_commands(
            commands=self.get_user_commands(),
            scope=BotCommandScopeDefault()
        )
        print("✅ Установлены команды по умолчанию для всех пользователей")

    async def set_user_commands_by_role(self, user_id: int):
        """Установка команд для конкретного пользователя на основе его роли"""
        try:
            user_role = await self.db.get_user_role(user_id)

            if user_role == UserRole.OWNER:
                commands = self.get_owner_commands()
                role_name = "владельца"
            elif user_role == UserRole.ADMIN:
                commands = self.get_admin_commands()
                role_name = "администратора"
            else:
                commands = self.get_user_commands()
                role_name = "пользователя"

            await self.bot.set_my_commands(
                commands=commands,
                scope=BotCommandScopeChat(chat_id=user_id)
            )

            print(f"✅ Установлены команды {role_name} для пользователя {user_id}")
            return True

        except Exception as e:
            print(f"❌ Ошибка установки команд для пользователя {user_id}: {e}")
            return False

    async def update_commands_for_all_users(self):
        """Обновление команд для всех пользователей в базе"""
        try:
            # Получаем всех пользователей с их ролями
            async with aiosqlite.connect(self.db.db_path) as db:
                cursor = await db.execute(
                    "SELECT telegram_id, role FROM users"
                )
                users = await cursor.fetchall()

            updated_count = 0
            for user_id, role in users:
                success = await self.set_user_commands_by_role(user_id)
                if success:
                    updated_count += 1

                # Небольшая пауза между запросами к API
                await asyncio.sleep(0.1)

            print(f"✅ Обновлены команды для {updated_count} пользователей")
            return updated_count

        except Exception as e:
            print(f"❌ Ошибка обновления команд для всех пользователей: {e}")
            return 0

    async def remove_user_commands(self, user_id: int):
        """Удаление персональных команд пользователя (возврат к командам по умолчанию)"""
        try:
            await self.bot.delete_my_commands(
                scope=BotCommandScopeChat(chat_id=user_id)
            )
            print(f"✅ Удалены персональные команды для пользователя {user_id}")
            return True
        except Exception as e:
            print(f"❌ Ошибка удаления команд для пользователя {user_id}: {e}")
            return False
from functools import wraps
from typing import Callable, List
from aiogram import types
from aiogram.filters import BaseFilter

from config import UserRole
from database import DatabaseManager


class RoleFilter(BaseFilter):
    """Фильтр для проверки ролей пользователей"""

    def __init__(self, allowed_roles: List[str]):
        self.allowed_roles = allowed_roles

    async def __call__(self, message: types.Message, db: DatabaseManager) -> bool:
        user_role = await db.get_user_role(message.from_user.id)
        return user_role in self.allowed_roles


def require_role(allowed_roles: List[str]):
    """Декоратор для проверки ролей пользователей"""

    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(message: types.Message, *args, **kwargs):
            # Получаем экземпляр DatabaseManager из kwargs или создаем новый
            db = kwargs.get('db') or DatabaseManager()

            user_role = await db.get_user_role(message.from_user.id)

            if user_role not in allowed_roles:
                await message.answer("❌ У вас недостаточно прав для выполнения этой команды.")
                return

            return await func(message, *args, **kwargs)

        return wrapper

    return decorator


class PermissionChecker:
    """Класс для проверки прав доступа"""

    def __init__(self, db: DatabaseManager):
        self.db = db

    async def is_owner(self, user_id: int) -> bool:
        """Проверка, является ли пользователь владельцем"""
        role = await self.db.get_user_role(user_id)
        return role == UserRole.OWNER

    async def is_admin(self, user_id: int) -> bool:
        """Проверка, является ли пользователь администратором"""
        role = await self.db.get_user_role(user_id)
        return role in [UserRole.ADMIN, UserRole.OWNER]

    async def is_user(self, user_id: int) -> bool:
        """Проверка, является ли пользователь обычным пользователем"""
        role = await self.db.get_user_role(user_id)
        return role is not None

    async def can_manage_links(self, user_id: int) -> bool:
        """Проверка возможности управления ссылками"""
        role = await self.db.get_user_role(user_id)
        return role in [UserRole.ADMIN, UserRole.OWNER]

    async def can_manage_users(self, user_id: int) -> bool:
        """Проверка возможности управления пользователями"""
        role = await self.db.get_user_role(user_id)
        return role == UserRole.OWNER
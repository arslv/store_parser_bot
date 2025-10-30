import asyncio
import logging
import sys
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN, OWNER_ID, UserRole
from database import DatabaseManager
from handlers import router
from link_checker import LinkChecker

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


async def setup_owner(db: DatabaseManager):
    """Установка первоначального владельца бота"""
    if OWNER_ID:
        # Проверяем, существует ли пользователь
        existing_role = await db.get_user_role(OWNER_ID)
        if existing_role is None:
            # Добавляем владельца если его нет в базе
            await db.add_user(OWNER_ID, role=UserRole.OWNER)
            logger.info(f"Добавлен владелец бота с ID: {OWNER_ID}")
        elif existing_role != UserRole.OWNER:
            # Обновляем роль до владельца если она другая
            await db.update_user_role(OWNER_ID, UserRole.OWNER)
            logger.info(f"Роль пользователя {OWNER_ID} обновлена до владельца")


async def setup_bot_commands(bot: Bot, db: DatabaseManager):
    """Установка команд бота при запуске"""
    from bot_commands import BotCommandsManager
    commands_manager = BotCommandsManager(bot, db)

    # Устанавливаем команды по умолчанию для всех пользователей
    await commands_manager.set_default_commands()

    logger.info("Команды бота установлены")


async def on_startup():
    """Функция, выполняемая при запуске бота"""
    logger.info("Запуск бота...")

    # Инициализация базы данных
    db = DatabaseManager()
    await db.init_database()
    logger.info("База данных инициализирована")

    # Установка владельца
    await setup_owner(db)

    logger.info("Бот успешно запущен!")


async def on_shutdown():
    """Функция, выполняемая при остановке бота"""
    logger.info("Остановка бота...")


async def main():
    """Главная функция"""

    # Проверка токена
    if not BOT_TOKEN:
        logger.error("Токен бота не найден! Установите переменную BOT_TOKEN в .env файле")
        return

    # Создание экземпляров бота и диспетчера
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )

    # Хранилище состояний FSM
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)

    # Инициализация базы данных
    db = DatabaseManager()
    await db.init_database()

    # Регистрация middleware для передачи db в handlers
    @dp.message.middleware()
    async def database_middleware(handler, event, data):
        data['db'] = db
        return await handler(event, data)

    # Подключение роутера
    dp.include_router(router)

    # Установка команд бота
    await setup_bot_commands(bot, db)

    # Регистрация функций запуска/остановки
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    # Создание и запуск LinkChecker
    link_checker = LinkChecker(db, bot)

    # Запуск мониторинга в фоне
    monitoring_task = asyncio.create_task(link_checker.start_monitoring())

    try:
        # Запуск бота
        await dp.start_polling(bot)
    except KeyboardInterrupt:
        logger.info("Получен сигнал остановки")
    finally:
        # Остановка мониторинга
        link_checker.stop_monitoring()
        monitoring_task.cancel()

        try:
            await monitoring_task
        except asyncio.CancelledError:
            logger.info("Мониторинг остановлен")

        # Закрытие бота
        await bot.session.close()
        logger.info("Бот остановлен")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Программа прервана пользователем")
import os
from dotenv import load_dotenv

load_dotenv()

# Токен бота
BOT_TOKEN = os.getenv("BOT_TOKEN")

# ID владельца бота (изначальный овнер)
OWNER_ID = int(os.getenv("OWNER_ID", "0"))

# Настройки базы данных
DATABASE_PATH = "app_monitor.db"

# Интервал проверки ссылок (в секундах) - 3 часа
CHECK_INTERVAL = 3 * 60 * 60  # 10800 секунд

# Роли пользователей
class UserRole:
    OWNER = "owner"
    ADMIN = "admin"
    USER = "user"
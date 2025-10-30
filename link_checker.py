import asyncio
import aiohttp
import logging
from typing import List, Dict, Any
from datetime import datetime

from database import DatabaseManager
from config import CHECK_INTERVAL


class LinkChecker:
    """Класс для проверки статуса ссылок на приложения"""

    def __init__(self, db: DatabaseManager, bot_instance=None):
        self.db = db
        self.bot = bot_instance
        self.is_running = False
        self.logger = logging.getLogger(__name__)

    async def check_single_link(self, link: str) -> tuple[str, int]:
        """Проверка одной ссылки и возврат статус кода"""
        try:
            timeout = aiohttp.ClientTimeout(total=30)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(link, allow_redirects=True) as response:
                    await self.db.update_last_checked(link)
                    return link, response.status
        except asyncio.TimeoutError:
            self.logger.warning(f"Таймаут при проверке ссылки: {link}")
            await self.db.update_last_checked(link)
            return link, 408  # Request Timeout
        except aiohttp.ClientError as e:
            self.logger.error(f"Ошибка клиента при проверке {link}: {e}")
            await self.db.update_last_checked(link)
            return link, 0  # Ошибка соединения
        except Exception as e:
            self.logger.error(f"Неожиданная ошибка при проверке {link}: {e}")
            await self.db.update_last_checked(link)
            return link, 0

    async def check_all_links(self) -> List[Dict[str, Any]]:
        """Проверка всех активных ссылок"""
        active_links = await self.db.get_active_links()
        if not active_links:
            self.logger.info("Нет активных ссылок для проверки")
            return []

        self.logger.info(f"Проверка {len(active_links)} ссылок...")

        # Создаем задачи для параллельной проверки
        tasks = []
        for link_data in active_links:
            task = asyncio.create_task(
                self.check_single_link(link_data['link'])
            )
            tasks.append(task)

        # Ждем выполнения всех задач
        results = await asyncio.gather(*tasks, return_exceptions=True)

        banned_apps = []

        for i, result in enumerate(results):
            if isinstance(result, Exception):
                self.logger.error(f"Ошибка при проверке ссылки {active_links[i]['link']}: {result}")
                continue

            link, status_code = result
            link_data = next((l for l in active_links if l['link'] == link), None)

            if not link_data:
                continue

            self.logger.info(f"Ссылка {link} вернула статус: {status_code}")

            # Если получили 404, помечаем как забаненное
            if status_code == 404:
                await self.db.update_link_status(link, True)
                banned_apps.append({
                    'name': link_data['name'],
                    'company': link_data['company'],
                    'link': link,
                    'geo': link_data['geo'],
                    'topic': link_data['topic'],
                    'provider': link_data['provider']
                })
                self.logger.warning(f"Приложение забанено: {link_data['name']} ({link})")
            elif status_code == 200:
                # Приложение доступно - ничего не делаем
                self.logger.info(f"Приложение доступно: {link_data['name']} ({link})")

        return banned_apps

    async def notify_users_about_banned_apps(self, banned_apps: List[Dict[str, Any]]):
        """Уведомление всех пользователей о забаненных приложениях"""
        if not banned_apps or not self.bot:
            return

        users = await self.db.get_all_users()
        self.logger.info(f"Отправка уведомлений {len(users)} пользователям о {len(banned_apps)} забаненных приложениях")

        for app in banned_apps:
            message = self._format_ban_notification(app)

            for user_id in users:
                try:
                    await self.bot.send_message(user_id, message, parse_mode='HTML')
                    await asyncio.sleep(0.1)  # Небольшая пауза между отправками
                except Exception as e:
                    self.logger.error(f"Ошибка отправки уведомления пользователю {user_id}: {e}")

    def _format_ban_notification(self, app: Dict[str, Any]) -> str:
        """Форматирование сообщения об забаненном приложении"""
        message = f"🚫 <b>ПРИЛОЖЕНИЕ ЗАБЛОКИРОВАНО</b>\n\n"
        message += f"📱 <b>Название:</b> {app['name']}\n"

        if app['company']:
            message += f"🏢 <b>Компания:</b> {app['company']}\n"
        if app['geo']:
            message += f"🌍 <b>География:</b> {app['geo']}\n"
        if app['topic']:
            message += f"📂 <b>Тематика:</b> {app['topic']}\n"
        if app['provider']:
            message += f"🔗 <b>Провайдер:</b> {app['provider']}\n"

        message += f"\n🔗 <b>Ссылка:</b> <code>{app['link']}</code>\n"
        message += f"⏰ <b>Время проверки:</b> {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}"

        return message

    async def start_monitoring(self):
        """Запуск мониторинга ссылок"""
        if self.is_running:
            self.logger.warning("Мониторинг уже запущен")
            return

        self.is_running = True
        self.logger.info(f"Запуск мониторинга ссылок. Интервал проверки: {CHECK_INTERVAL // 3600} часов")

        while self.is_running:
            try:
                self.logger.info("Начало проверки всех ссылок...")
                banned_apps = await self.check_all_links()

                if banned_apps:
                    await self.notify_users_about_banned_apps(banned_apps)
                    self.logger.info(f"Найдено и обработано {len(banned_apps)} забаненных приложений")
                else:
                    self.logger.info("Забаненных приложений не найдено")

                # Ждем следующую проверку
                self.logger.info(f"Следующая проверка через {CHECK_INTERVAL // 3600} часов")
                await asyncio.sleep(CHECK_INTERVAL)

            except Exception as e:
                self.logger.error(f"Ошибка в цикле мониторинга: {e}")
                await asyncio.sleep(300)  # Пауза 5 минут при ошибке

    def stop_monitoring(self):
        """Остановка мониторинга"""
        self.logger.info("Остановка мониторинга ссылок")
        self.is_running = False
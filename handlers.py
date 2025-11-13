import re
import asyncio
from aiogram import Router, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from database import DatabaseManager
from permissions import PermissionChecker
from config import UserRole

# Создаем router для обработчиков
router = Router()


# Состояния для FSM (больше не используются, оставлены для совместимости)
class RemoveLinkStates(StatesGroup):
    pass


class AddLinkStates(StatesGroup):
    pass


class PromoteAdminStates(StatesGroup):
    pass


# Регулярное выражение для проверки URL
URL_PATTERN = re.compile(
    r'^https?://'
    r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'
    r'localhost|'
    r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'
    r'(?::\d+)?'
    r'(?:/?|[/?]\S+)$', re.IGNORECASE)


def is_valid_url(url: str) -> bool:
    """Проверка валидности URL"""
    return bool(URL_PATTERN.match(url))


def parse_app_data(text: str) -> dict:
    """
    Парсинг данных приложения из строки формата:
    ссылка | название | компания | гео | тематика
    Компания, гео и тематика опциональны
    """
    parts = [p.strip() for p in text.split('|')]

    if len(parts) < 2:
        return None

    result = {
        'link': parts[0] if len(parts) > 0 else None,
        'name': parts[1] if len(parts) > 1 else None,
        'company': parts[2] if len(parts) > 2 and parts[2] else None,
        'geo': parts[3] if len(parts) > 3 and parts[3] else None,
        'topic': parts[4] if len(parts) > 4 and parts[4] else None,
    }

    return result


# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ДЛЯ ОБРАБОТКИ КОМАНД

async def process_add_link_direct(message: Message, params: str, db: DatabaseManager):
    """Обработка добавления ссылки напрямую из команды"""
    data = parse_app_data(params.strip())

    if not data:
        await message.answer(
            "❌ Неверный формат\n\n"
            "Используйте: <code>/add_link ссылка | название | компания | гео | тематика</code>",
            parse_mode='HTML'
        )
        return

    if not is_valid_url(data['link']):
        await message.answer("❌ Неверный формат ссылки")
        return

    if not data['name']:
        await message.answer("❌ Название обязательно")
        return

    check_msg = await message.answer("🔄 Проверяю доступность...")

    from link_checker import LinkChecker
    link_checker = LinkChecker(db, None)

    try:
        link, status_code = await link_checker.check_single_link(data['link'])

        if status_code == 200:
            success = await db.add_app_link(
                link=data['link'],
                name=data['name'],
                created_by=message.from_user.id,
                company=data.get('company'),
                geo=data.get('geo'),
                topic=data.get('topic'),
                provider=None
            )

            if success:
                msg = "✅ <b>Добавлено</b>\n\n"
                msg += f"📱 {data['name']}\n"
                if data.get('company'):
                    msg += f"🏢 {data['company']}\n"
                if data.get('geo'):
                    msg += f"🌍 {data['geo']}\n"
                if data.get('topic'):
                    msg += f"📂 {data['topic']}\n"
                msg += f"📊 Статус: ✅ Доступно (HTTP {status_code})"

                await check_msg.edit_text(msg, parse_mode='HTML')
            else:
                await check_msg.edit_text(
                    "❌ <b>Ошибка добавления</b>\n\n"
                    "Эта ссылка уже существует в базе данных",
                    parse_mode='HTML'
                )

        elif status_code == 404:
            success = await db.add_app_link(
                link=data['link'],
                name=data['name'],
                created_by=message.from_user.id,
                company=data.get('company'),
                geo=data.get('geo'),
                topic=data.get('topic'),
                provider=None
            )

            if success:
                await db.update_link_status(data['link'], True)

                msg = "⚠️ <b>Добавлено (заблокировано)</b>\n\n"
                msg += f"📱 {data['name']}\n"
                if data.get('company'):
                    msg += f"🏢 {data['company']}\n"
                if data.get('geo'):
                    msg += f"🌍 {data['geo']}\n"
                if data.get('topic'):
                    msg += f"📂 {data['topic']}\n"
                msg += f"📊 Статус: 🚫 Заблокировано (HTTP 404)"

                await check_msg.edit_text(msg, parse_mode='HTML')
            else:
                await check_msg.edit_text(
                    "❌ <b>Ошибка добавления</b>\n\n"
                    "Эта ссылка уже существует в базе данных",
                    parse_mode='HTML'
                )

        else:
            success = await db.add_app_link(
                link=data['link'],
                name=data['name'],
                created_by=message.from_user.id,
                company=data.get('company'),
                geo=data.get('geo'),
                topic=data.get('topic'),
                provider=None
            )

            if success:
                status_text = "Ошибка соединения" if status_code == 0 else f"HTTP {status_code}"

                msg = "⚠️ <b>Добавлено (с предупреждением)</b>\n\n"
                msg += f"📱 {data['name']}\n"
                if data.get('company'):
                    msg += f"🏢 {data['company']}\n"
                if data.get('geo'):
                    msg += f"🌍 {data['geo']}\n"
                if data.get('topic'):
                    msg += f"📂 {data['topic']}\n"
                msg += f"📊 Статус: ⚠️ {status_text}"

                await check_msg.edit_text(msg, parse_mode='HTML')
            else:
                await check_msg.edit_text("❌ Ошибка добавления")

    except Exception as e:
        success = await db.add_app_link(
            link=data['link'],
            name=data['name'],
            created_by=message.from_user.id,
            company=data.get('company'),
            geo=data.get('geo'),
            topic=data.get('topic'),
            provider=None
        )

        if success:
            msg = "⚠️ <b>Добавлено (ошибка проверки)</b>\n\n"
            msg += f"📱 {data['name']}\n"
            msg += f"📊 Статус: ❌ Ошибка проверки"
            await check_msg.edit_text(msg, parse_mode='HTML')
        else:
            await check_msg.edit_text("❌ Ошибка добавления")

        print(f"Ошибка при проверке ссылки: {e}")


async def process_promote_admin_direct(message: Message, user_id_str: str, db: DatabaseManager):
    """Обработка назначения администратора напрямую из команды"""
    try:
        if not user_id_str.strip().isdigit():
            await message.answer(
                "❌ ID должен быть числом\n"
                "Пример: <code>/promote_admin 123456789</code>",
                parse_mode='HTML'
            )
            return

        user_id = int(user_id_str.strip())

        current_role = await db.get_user_role(user_id)

        if current_role == UserRole.OWNER:
            await message.answer("❌ Пользователь уже владелец")
            return

        if current_role == UserRole.ADMIN:
            await message.answer("❌ Пользователь уже администратор")
            return

        if current_role is None:
            await db.add_user(user_id, None, None, UserRole.ADMIN)

            from bot_commands import BotCommandsManager
            commands_manager = BotCommandsManager(message.bot, db)
            await commands_manager.set_user_commands_by_role(user_id)

            await message.answer(f"✅ Пользователь {user_id} назначен администратором")
        else:
            success = await db.update_user_role(user_id, UserRole.ADMIN)
            if success:
                from bot_commands import BotCommandsManager
                commands_manager = BotCommandsManager(message.bot, db)
                await commands_manager.set_user_commands_by_role(user_id)

                await message.answer(f"✅ Пользователь {user_id} назначен администратором")
            else:
                await message.answer("❌ Ошибка назначения")

    except ValueError:
        await message.answer(
            "❌ Неверный формат\n"
            "Пример: <code>/promote_admin 123456789</code>",
            parse_mode='HTML'
        )
        return
    except Exception as e:
        await message.answer("❌ Ошибка назначения")
        print(f"Ошибка при назначении админа: {e}")


async def process_remove_links_direct(message: Message, indices_text: str, db: DatabaseManager):
    """Обработка удаления приложений напрямую из команды"""
    try:
        indices = [int(x.strip()) for x in indices_text.split()]

        links = await db.get_all_app_links()

        if not links:
            await message.answer("❌ Нет приложений для удаления")
            return

        invalid_indices = [i for i in indices if i < 1 or i > len(links)]
        if invalid_indices:
            await message.answer(
                f"❌ Неверные номера: {', '.join(map(str, invalid_indices))}\n"
                f"Доступно: 1-{len(links)}\n\n"
                "Пример: <code>/remove_link 1 3 5</code>",
                parse_mode='HTML'
            )
            return

        unique_indices = sorted(set(indices), reverse=True)

        removed_apps = []
        failed_removals = []

        for index in unique_indices:
            link_to_remove = links[index - 1]
            success = await db.remove_app_link(link_to_remove['link'])

            if success:
                removed_apps.append(f"{index}. {link_to_remove['name']}")
            else:
                failed_removals.append(f"{index}. {link_to_remove['name']}")

        response = ""

        if removed_apps:
            response += "✅ <b>Удалено:</b>\n"
            response += "\n".join(removed_apps)

        if failed_removals:
            if response:
                response += "\n\n"
            response += "❌ <b>Ошибка удаления:</b>\n"
            response += "\n".join(failed_removals)

        if not response:
            response = "❌ Не удалось удалить"

        await message.answer(response, parse_mode='HTML')

    except ValueError:
        await message.answer(
            "❌ Неверный формат\n\n"
            "Пример: <code>/remove_link 1 3 5</code>",
            parse_mode='HTML'
        )
        return
    except Exception as e:
        await message.answer("❌ Ошибка удаления")
        print(f"Ошибка при удалении: {e}")


# КОМАНДЫ

@router.message(Command("start"))
async def cmd_start(message: Message, db: DatabaseManager):
    """Обработчик команды /start"""
    user = message.from_user

    await db.add_user(
        telegram_id=user.id,
        username=user.username,
        full_name=user.full_name
    )

    user_role = await db.get_user_role(user.id)

    from bot_commands import BotCommandsManager
    commands_manager = BotCommandsManager(message.bot, db)
    await commands_manager.set_user_commands_by_role(user.id)

    welcome_text = f"👋 Привет, {user.first_name}!\n\n"
    welcome_text += "🤖 Бот для мониторинга приложений в App Store\n\n"

    if user_role == UserRole.OWNER:
        welcome_text += "👑 <b>Роль:</b> Владелец\n"
        welcome_text += "📋 <b>Команды:</b>\n"
        welcome_text += "/add_link • /remove_link • /show_all\n"
        welcome_text += "/check_now • /promote_admin"
    elif user_role == UserRole.ADMIN:
        welcome_text += "⚡ <b>Роль:</b> Администратор\n"
        welcome_text += "📋 <b>Команды:</b>\n"
        welcome_text += "/add_link • /remove_link\n"
        welcome_text += "/show_all • /check_now"
    else:
        welcome_text += "👤 <b>Роль:</b> Пользователь\n"
        welcome_text += "📱 Вы получаете уведомления о заблокированных приложениях"

    await message.answer(welcome_text, parse_mode='HTML')


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    """Отмена текущей операции (больше не используется, но оставлена для совместимости)"""
    await state.clear()
    await message.answer("✅ Все операции очищены")


@router.message(Command("add_link"))
async def cmd_add_link(message: Message, db: DatabaseManager):
    """Добавление новой ссылки в одну команду"""
    checker = PermissionChecker(db)
    if not await checker.can_manage_links(message.from_user.id):
        await message.answer("❌ Недостаточно прав")
        return

    command_text = message.text.strip()

    if command_text == "/add_link" or len(command_text.split(maxsplit=1)) < 2:
        help_text = (
            "📎 <b>Добавление приложения</b>\n\n"
            "Формат: <code>/add_link ссылка | название | компания | гео | тематика</code>\n\n"
            "<b>Примеры:</b>\n"
            "• <code>/add_link https://apps.apple.com/app/id123 | MyApp</code>\n"
            "• <code>/add_link https://apps.apple.com/app/id123 | MyApp | Apple Inc</code>\n"
            "• <code>/add_link https://apps.apple.com/app/id123 | MyApp | Apple | US | Finance</code>\n\n"
            "💡 Компания, гео и тематика — опционально"
        )
        await message.answer(help_text, parse_mode='HTML')
        return

    params = command_text.split(maxsplit=1)[1]
    await process_add_link_direct(message, params, db)


@router.message(Command("remove_link"))
async def cmd_remove_link(message: Message, db: DatabaseManager):
    """Удаление ссылок в одну команду"""
    checker = PermissionChecker(db)
    if not await checker.can_manage_links(message.from_user.id):
        await message.answer("❌ Недостаточно прав")
        return

    command_text = message.text.strip()

    if command_text == "/remove_link" or len(command_text.split(maxsplit=1)) < 2:
        links = await db.get_all_app_links()

        if not links:
            await message.answer("📭 Нет приложений")
            return

        msg = "🗑 <b>Удаление приложений</b>\n\n"
        msg += "Формат: <code>/remove_link номера через пробел</code>\n"
        msg += "Пример: <code>/remove_link 1 3 5</code>\n\n"

        for i, link in enumerate(links, 1):
            status = "🚫" if link['is_banned'] else "✅"
            company_info = f" • {link['company']}" if link['company'] else ""

            msg += f"<b>{i}.</b> {status} {link['name']}{company_info}\n"

            if len(msg) > 3500:
                await message.answer(msg, parse_mode='HTML')
                msg = ""

        if msg:
            await message.answer(msg, parse_mode='HTML')
        return

    indices_text = command_text.split(maxsplit=1)[1]
    await process_remove_links_direct(message, indices_text, db)


@router.message(Command("show_all"))
async def cmd_show_all(message: Message, db: DatabaseManager):
    """Показать все ссылки"""
    checker = PermissionChecker(db)
    if not await checker.can_manage_links(message.from_user.id):
        await message.answer("❌ Недостаточно прав")
        return

    links = await db.get_all_app_links()

    if not links:
        await message.answer("📭 Нет приложений")
        return

    msg = f"📱 <b>Всего приложений:</b> {len(links)}\n\n"

    for i, link in enumerate(links, 1):
        status = "🚫" if link['is_banned'] else "✅"

        msg += f"{status} <b>{i}. {link['name']}</b>\n"

        info_parts = []
        if link['company']:
            info_parts.append(f"🏢 {link['company']}")
        if link['geo']:
            info_parts.append(f"🌍 {link['geo']}")
        if link['topic']:
            info_parts.append(f"📂 {link['topic']}")

        if info_parts:
            msg += f"   {' • '.join(info_parts)}\n"

        msg += f"   <code>{link['link']}</code>\n"

        if link['last_checked']:
            msg += f"   ⏰ {link['last_checked'][:16].replace('T', ' ')}\n"

        msg += "\n"

        if len(msg) > 3500:
            await message.answer(msg, parse_mode='HTML')
            msg = ""

    if msg:
        await message.answer(msg, parse_mode='HTML')


@router.message(Command("promote_admin"))
async def cmd_promote_admin(message: Message, db: DatabaseManager):
    """Назначить администратора в одну команду"""
    checker = PermissionChecker(db)
    if not await checker.can_manage_users(message.from_user.id):
        await message.answer("❌ Недостаточно прав")
        return

    command_text = message.text.strip()

    if command_text == "/promote_admin" or len(command_text.split()) < 2:
        help_text = (
            "👑 <b>Назначение администратора</b>\n\n"
            "Формат: <code>/promote_admin Telegram_ID</code>\n\n"
            "<b>Пример:</b> <code>/promote_admin 123456789</code>\n\n"
            "💡 Узнать ID: @userinfobot"
        )
        await message.answer(help_text, parse_mode='HTML')
        return

    user_id_str = command_text.split()[1]
    await process_promote_admin_direct(message, user_id_str, db)


@router.message(Command("check_now"))
async def cmd_check_now(message: Message, db: DatabaseManager):
    """Принудительная проверка всех ссылок"""
    checker = PermissionChecker(db)
    if not await checker.can_manage_links(message.from_user.id):
        await message.answer("❌ Недостаточно прав")
        return

    status_msg = await message.answer("🔄 <b>Проверяю ссылки...</b>", parse_mode='HTML')

    active_links = await db.get_active_links()

    if not active_links:
        await status_msg.edit_text("📭 Нет активных ссылок")
        return

    await status_msg.edit_text(f"🔄 <b>Проверяю {len(active_links)} ссылок...</b>", parse_mode='HTML')

    from link_checker import LinkChecker
    link_checker = LinkChecker(db, None)

    try:
        banned_apps = await link_checker.check_all_links()

        if banned_apps:
            link_checker.bot = message.bot
            await link_checker.notify_users_about_banned_apps(banned_apps)

            report = f"⚠️ <b>Проверка завершена</b>\n\n"
            report += f"📊 Проверено: {len(active_links)}\n"
            report += f"🚫 Заблокировано: {len(banned_apps)}\n\n"
            report += "<b>Список:</b>\n"

            for i, app in enumerate(banned_apps, 1):
                report += f"{i}. {app['name']}"
                if app.get('company'):
                    report += f" • {app['company']}"
                report += "\n"

            report += f"\n📢 Уведомления отправлены"

        else:
            report = f"✅ <b>Проверка завершена</b>\n\n"
            report += f"📊 Проверено: {len(active_links)}\n"
            report += f"🚫 Заблокировано: 0\n\n"
            report += "Все приложения доступны 🎉"

        await status_msg.edit_text(report, parse_mode='HTML')

    except Exception as e:
        error_msg = f"❌ <b>Ошибка проверки</b>\n\n{str(e)}"
        await status_msg.edit_text(error_msg, parse_mode='HTML')
        print(f"Ошибка принудительной проверки: {e}")


# ПОСЛЕДНИЙ обработчик для неизвестных сообщений
@router.message()
async def handle_unknown_message(message: Message):
    """Обработка неожиданных сообщений"""
    await message.answer("❓ Неизвестная команда\n/start для просмотра команд")
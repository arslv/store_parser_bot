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


# Состояния для FSM
class AddLinkStates(StatesGroup):
    waiting_for_link = State()
    waiting_for_name = State()
    waiting_for_company = State()
    waiting_for_geo = State()
    waiting_for_topic = State()
    waiting_for_provider = State()


class RemoveLinkStates(StatesGroup):
    waiting_for_indices = State()


class PromoteAdminStates(StatesGroup):
    waiting_for_user = State()


# Регулярное выражение для проверки URL
URL_PATTERN = re.compile(
    r'^https?://'  # http:// or https://
    r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'  # domain...
    r'localhost|'  # localhost...
    r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # ...or ip
    r'(?::\d+)?'  # optional port
    r'(?:/?|[/?]\S+)$', re.IGNORECASE)


def is_valid_url(url: str) -> bool:
    """Проверка валидности URL"""
    return bool(URL_PATTERN.match(url))


# ВАЖНО: Команды должны быть ПЕРЕД обработчиками состояний!

@router.message(Command("start"))
async def cmd_start(message: Message, db: DatabaseManager):
    """Обработчик команды /start"""
    user = message.from_user

    # Добавляем пользователя в базу если его нет
    await db.add_user(
        telegram_id=user.id,
        username=user.username,
        full_name=user.full_name
    )

    # Получаем роль пользователя
    user_role = await db.get_user_role(user.id)

    # Обновляем команды пользователя на основе его роли
    from bot_commands import BotCommandsManager
    commands_manager = BotCommandsManager(message.bot, db)
    await commands_manager.set_user_commands_by_role(user.id)

    welcome_text = f"👋 Привет, {user.first_name}!\n\n"
    welcome_text += "🤖 Я бот для мониторинга приложений в App Store.\n\n"

    if user_role == UserRole.OWNER:
        welcome_text += "👑 <b>Ваша роль:</b> Владелец\n"
        welcome_text += "🔧 <b>Доступные команды:</b>\n"
        welcome_text += "• /add_link - Добавить ссылку на приложение\n"
        welcome_text += "• /remove_link - Удалить ссылку\n"
        welcome_text += "• /show_all - Показать все ссылки\n"
        welcome_text += "• /check_now - Принудительная проверка всех ссылок\n"
        welcome_text += "• /promote_admin - Назначить администратора"
    elif user_role == UserRole.ADMIN:
        welcome_text += "⚡ <b>Ваша роль:</b> Администратор\n"
        welcome_text += "🔧 <b>Доступные команды:</b>\n"
        welcome_text += "• /add_link - Добавить ссылку на приложение\n"
        welcome_text += "• /remove_link - Удалить ссылку\n"
        welcome_text += "• /show_all - Показать все ссылки\n"
        welcome_text += "• /check_now - Принудительная проверка всех ссылок"
    else:
        welcome_text += "👤 <b>Ваша роль:</b> Пользователь\n"
        welcome_text += "📱 Вы будете получать уведомления о заблокированных приложениях."

    welcome_text += "\n\n💡 <b>Совет:</b> Введите <code>/</code> чтобы увидеть все доступные команды в меню!"

    await message.answer(welcome_text, parse_mode='HTML')


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    """Отмена текущей операции - ВАЖНО: должна быть перед всеми состояниями!"""
    current_state = await state.get_state()
    await state.clear()

    if current_state:
        await message.answer("❌ Операция отменена.")
    else:
        await message.answer("❌ Нет активных операций для отмены.")


@router.message(Command("add_link"))
async def cmd_add_link(message: Message, state: FSMContext, db: DatabaseManager):
    """Начало добавления новой ссылки"""
    # Проверяем права
    checker = PermissionChecker(db)
    if not await checker.can_manage_links(message.from_user.id):
        await message.answer("❌ У вас недостаточно прав для добавления ссылок.")
        return

    await message.answer(
        "📎 Отправьте ссылку на приложение в App Store:\n\n"
        "Пример: https://apps.apple.com/us/app/...\n\n"
        "Для отмены отправьте /cancel"
    )
    await state.set_state(AddLinkStates.waiting_for_link)


@router.message(Command("remove_link"))
async def cmd_remove_link(message: Message, state: FSMContext, db: DatabaseManager):
    """Начало удаления ссылки с показом списка"""
    # Проверяем права
    checker = PermissionChecker(db)
    if not await checker.can_manage_links(message.from_user.id):
        await message.answer("❌ У вас недостаточно прав для удаления ссылок.")
        return

    # Получаем все ссылки
    links = await db.get_all_app_links()

    if not links:
        await message.answer("📭 Нет приложений для удаления.")
        return

    # Сохраняем список в состояние для последующего использования
    await state.update_data(links=links)

    # Формируем список для удаления
    msg = "🗑 <b>Выберите приложения для удаления</b>\n\n"
    msg += "Отправьте номера приложений через пробел (например: 1 3 5)\n\n"

    for i, link in enumerate(links, 1):
        status = "🚫 Заблокировано" if link['is_banned'] else "✅ Активно"
        company_info = f" ({link['company']})" if link['company'] else ""

        msg += f"<b>{i}.</b> {link['name']}{company_info} - {status}\n"

        # Если сообщение становится слишком длинным, отправляем часть
        if len(msg) > 3500:
            await message.answer(msg, parse_mode='HTML')
            msg = ""

    if msg:
        msg += "\nДля отмены отправьте /cancel"
        await message.answer(msg, parse_mode='HTML')

    await state.set_state(RemoveLinkStates.waiting_for_indices)


@router.message(Command("show_all"))
async def cmd_show_all(message: Message, db: DatabaseManager):
    """Показать все ссылки"""
    # Проверяем права
    checker = PermissionChecker(db)
    if not await checker.can_manage_links(message.from_user.id):
        await message.answer("❌ У вас недостаточно прав для просмотра ссылок.")
        return

    links = await db.get_all_app_links()

    if not links:
        await message.answer("📭 Пока что нет добавленных ссылок.")
        return

    msg = f"📱 <b>Всего приложений:</b> {len(links)}\n\n"

    for i, link in enumerate(links, 1):
        status = "🚫 Заблокировано" if link['is_banned'] else "✅ Активно"

        msg += f"<b>{i}. {link['name']}</b>\n"
        msg += f"   📊 Статус: {status}\n"

        if link['company']:
            msg += f"   🏢 Компания: {link['company']}\n"
        if link['geo']:
            msg += f"   🌍 География: {link['geo']}\n"
        if link['topic']:
            msg += f"   📂 Тематика: {link['topic']}\n"
        if link['provider']:
            msg += f"   🔗 Провайдер: {link['provider']}\n"

        msg += f"   🔗 Ссылка: <code>{link['link']}</code>\n"

        if link['last_checked']:
            msg += f"   ⏰ Проверено: {link['last_checked'][:19].replace('T', ' ')}\n"

        msg += "\n"

        # Отправляем сообщение частями, если оно становится слишком длинным
        if len(msg) > 3500:  # Оставляем место для следующих записей
            await message.answer(msg, parse_mode='HTML')
            msg = ""

    if msg:
        await message.answer(msg, parse_mode='HTML')


@router.message(Command("promote_admin"))
async def cmd_promote_admin(message: Message, state: FSMContext, db: DatabaseManager):
    """Назначить администратора (только для владельцев)"""
    # Проверяем права
    checker = PermissionChecker(db)
    if not await checker.can_manage_users(message.from_user.id):
        await message.answer("❌ У вас недостаточно прав для назначения администраторов.")
        return

    await message.answer(
        "👑 <b>Назначение администратора</b>\n\n"
        "Перешлите сообщение от пользователя, которого нужно сделать администратором, "
        "или отправьте его Telegram ID.\n\n"
        "Для отмены отправьте /cancel",
        parse_mode='HTML'
    )
    await state.set_state(PromoteAdminStates.waiting_for_user)


@router.message(Command("check_now"))
async def cmd_check_now(message: Message, db: DatabaseManager):
    """Принудительная проверка всех ссылок (только для админов/владельцев)"""
    # Проверяем права
    checker = PermissionChecker(db)
    if not await checker.can_manage_links(message.from_user.id):
        await message.answer("❌ У вас недостаточно прав для принудительной проверки ссылок.")
        return

    # Отправляем сообщение о начале проверки
    status_msg = await message.answer("🔄 <b>Начинаю принудительную проверку всех ссылок...</b>", parse_mode='HTML')

    # Получаем активные ссылки для проверки
    active_links = await db.get_active_links()

    if not active_links:
        await status_msg.edit_text("📭 Нет активных ссылок для проверки.")
        return

    await status_msg.edit_text(f"🔄 <b>Проверяю {len(active_links)} ссылок...</b>", parse_mode='HTML')

    # Импортируем LinkChecker здесь, чтобы избежать циклических импортов
    from link_checker import LinkChecker

    # Создаем экземпляр LinkChecker без бота (уведомления не отправляем)
    link_checker = LinkChecker(db, None)

    try:
        # Запускаем проверку
        banned_apps = await link_checker.check_all_links()

        # Формируем отчет
        if banned_apps:
            # Если есть забаненные приложения - отправляем уведомления всем пользователям
            link_checker.bot = message.bot  # Временно устанавливаем бота для уведомлений
            await link_checker.notify_users_about_banned_apps(banned_apps)

            report = f"⚠️ <b>Проверка завершена!</b>\n\n"
            report += f"🔍 Проверено ссылок: {len(active_links)}\n"
            report += f"🚫 Найдено заблокированных: {len(banned_apps)}\n\n"
            report += "<b>Заблокированные приложения:</b>\n"

            for i, app in enumerate(banned_apps, 1):
                report += f"{i}. {app['name']}"
                if app.get('company'):
                    report += f" ({app['company']})"
                report += "\n"

            report += f"\n📢 Уведомления отправлены всем пользователям."

        else:
            report = f"✅ <b>Проверка завершена успешно!</b>\n\n"
            report += f"🔍 Проверено ссылок: {len(active_links)}\n"
            report += f"🚫 Заблокированных приложений: 0\n\n"
            report += "Все приложения доступны! 🎉"

        await status_msg.edit_text(report, parse_mode='HTML')

    except Exception as e:
        error_msg = f"❌ <b>Ошибка при проверке ссылок!</b>\n\n"
        error_msg += f"Детали: {str(e)}"
        await status_msg.edit_text(error_msg, parse_mode='HTML')
        print(f"Ошибка принудительной проверки: {e}")


# ОБРАБОТЧИКИ СОСТОЯНИЙ (после команд!)

@router.message(AddLinkStates.waiting_for_link)
async def process_link(message: Message, state: FSMContext):
    """Обработка введенной ссылки"""
    link = message.text.strip()

    if not is_valid_url(link):
        await message.answer(
            "❌ Неверный формат ссылки. Пожалуйста, введите корректную ссылку:\n\n"
            "Пример: https://apps.apple.com/us/app/...\n\n"
            "Для отмены отправьте /cancel"
        )
        return

    await state.update_data(link=link)
    await message.answer("📱 Теперь введите название приложения:\n\nДля отмены отправьте /cancel")
    await state.set_state(AddLinkStates.waiting_for_name)


@router.message(AddLinkStates.waiting_for_name)
async def process_name(message: Message, state: FSMContext):
    """Обработка названия приложения"""
    name = message.text.strip()

    if not name:
        await message.answer("❌ Название не может быть пустым. Попробуйте еще раз:\n\nДля отмены отправьте /cancel")
        return

    await state.update_data(name=name)
    await message.answer(
        "🏢 Введите название компании (или отправьте /skip для пропуска):\n\nДля отмены отправьте /cancel"
    )
    await state.set_state(AddLinkStates.waiting_for_company)


@router.message(AddLinkStates.waiting_for_company)
async def process_company(message: Message, state: FSMContext):
    """Обработка названия компании"""
    company = message.text.strip() if message.text != "/skip" else None

    await state.update_data(company=company)
    await message.answer(
        "🌍 Введите географию (или отправьте /skip для пропуска):\n\nДля отмены отправьте /cancel"
    )
    await state.set_state(AddLinkStates.waiting_for_geo)


@router.message(AddLinkStates.waiting_for_geo)
async def process_geo(message: Message, state: FSMContext):
    """Обработка географии"""
    geo = message.text.strip() if message.text != "/skip" else None

    await state.update_data(geo=geo)
    await message.answer(
        "📂 Введите тематику (или отправьте /skip для пропуска):\n\nДля отмены отправьте /cancel"
    )
    await state.set_state(AddLinkStates.waiting_for_topic)


@router.message(AddLinkStates.waiting_for_topic)
async def process_topic(message: Message, state: FSMContext):
    """Обработка тематики"""
    topic = message.text.strip() if message.text != "/skip" else None

    await state.update_data(topic=topic)
    await message.answer(
        "🔗 Введите провайдера (или отправьте /skip для пропуска):\n\nДля отмены отправьте /cancel"
    )
    await state.set_state(AddLinkStates.waiting_for_provider)


@router.message(AddLinkStates.waiting_for_provider)
async def process_provider(message: Message, state: FSMContext, db: DatabaseManager):
    """Финальная обработка и сохранение данных с проверкой ссылки"""
    provider = message.text.strip() if message.text != "/skip" else None

    # Получаем все собранные данные
    data = await state.get_data()
    data['provider'] = provider

    # Отправляем сообщение о начале проверки
    check_msg = await message.answer("🔄 Проверяю доступность ссылки перед добавлением...")

    # Импортируем LinkChecker для проверки
    from link_checker import LinkChecker
    link_checker = LinkChecker(db, None)

    try:
        # Проверяем ссылку
        link, status_code = await link_checker.check_single_link(data['link'])

        # Анализируем результат проверки
        if status_code == 200:
            # Ссылка доступна - сохраняем в базу
            success = await db.add_app_link(
                link=data['link'],
                name=data['name'],
                created_by=message.from_user.id,
                company=data.get('company'),
                geo=data.get('geo'),
                topic=data.get('topic'),
                provider=data.get('provider')
            )

            if success:
                # Формируем сообщение с информацией о добавленном приложении
                msg = "✅ <b>Ссылка успешно добавлена и проверена!</b>\n\n"
                msg += f"📱 <b>Название:</b> {data['name']}\n"
                msg += f"🔗 <b>Ссылка:</b> <code>{data['link']}</code>\n"
                msg += f"📊 <b>Статус проверки:</b> ✅ Доступно (HTTP {status_code})\n"

                if data.get('company'):
                    msg += f"🏢 <b>Компания:</b> {data['company']}\n"
                if data.get('geo'):
                    msg += f"🌍 <b>География:</b> {data['geo']}\n"
                if data.get('topic'):
                    msg += f"📂 <b>Тематика:</b> {data['topic']}\n"
                if data.get('provider'):
                    msg += f"🔗 <b>Провайдер:</b> {data['provider']}\n"

                await check_msg.edit_text(msg, parse_mode='HTML')
            else:
                await check_msg.edit_text(
                    "❌ Ошибка при добавлении ссылки в базу данных. "
                    "Возможно, такая ссылка уже существует."
                )

        elif status_code == 404:
            # Ссылка недоступна (404) - все равно добавляем, но помечаем как забаненную
            success = await db.add_app_link(
                link=data['link'],
                name=data['name'],
                created_by=message.from_user.id,
                company=data.get('company'),
                geo=data.get('geo'),
                topic=data.get('topic'),
                provider=data.get('provider')
            )

            if success:
                # Сразу помечаем как забаненное
                await db.update_link_status(data['link'], True)

                msg = "⚠️ <b>Ссылка добавлена, но приложение заблокировано!</b>\n\n"
                msg += f"📱 <b>Название:</b> {data['name']}\n"
                msg += f"🔗 <b>Ссылка:</b> <code>{data['link']}</code>\n"
                msg += f"📊 <b>Статус проверки:</b> 🚫 Заблокировано (HTTP 404)\n"

                if data.get('company'):
                    msg += f"🏢 <b>Компания:</b> {data['company']}\n"
                if data.get('geo'):
                    msg += f"🌍 <b>География:</b> {data['geo']}\n"
                if data.get('topic'):
                    msg += f"📂 <b>Тематика:</b> {data['topic']}\n"
                if data.get('provider'):
                    msg += f"🔗 <b>Провайдер:</b> {data['provider']}\n"

                msg += "\n⚠️ Приложение будет помечено как заблокированное."

                await check_msg.edit_text(msg, parse_mode='HTML')
            else:
                await check_msg.edit_text(
                    "❌ Ошибка при добавлении ссылки в базу данных. "
                    "Возможно, такая ссылка уже существует."
                )

        else:
            # Другие статус коды (таймаут, ошибка соединения и т.д.)
            # Добавляем как активное, но предупреждаем
            success = await db.add_app_link(
                link=data['link'],
                name=data['name'],
                created_by=message.from_user.id,
                company=data.get('company'),
                geo=data.get('geo'),
                topic=data.get('topic'),
                provider=data.get('provider')
            )

            if success:
                status_text = "Ошибка соединения" if status_code == 0 else f"HTTP {status_code}"

                msg = "⚠️ <b>Ссылка добавлена с предупреждением!</b>\n\n"
                msg += f"📱 <b>Название:</b> {data['name']}\n"
                msg += f"🔗 <b>Ссылка:</b> <code>{data['link']}</code>\n"
                msg += f"📊 <b>Статус проверки:</b> ⚠️ {status_text}\n"

                if data.get('company'):
                    msg += f"🏢 <b>Компания:</b> {data['company']}\n"
                if data.get('geo'):
                    msg += f"🌍 <b>География:</b> {data['geo']}\n"
                if data.get('topic'):
                    msg += f"📂 <b>Тематика:</b> {data['topic']}\n"
                if data.get('provider'):
                    msg += f"🔗 <b>Провайдер:</b> {data['provider']}\n"

                msg += f"\n⚠️ Не удалось проверить доступность. Приложение добавлено как активное."

                await check_msg.edit_text(msg, parse_mode='HTML')
            else:
                await check_msg.edit_text(
                    "❌ Ошибка при добавлении ссылки в базу данных. "
                    "Возможно, такая ссылка уже существует."
                )

    except Exception as e:
        # При ошибке проверки все равно добавляем приложение
        success = await db.add_app_link(
            link=data['link'],
            name=data['name'],
            created_by=message.from_user.id,
            company=data.get('company'),
            geo=data.get('geo'),
            topic=data.get('topic'),
            provider=data.get('provider')
        )

        if success:
            msg = "⚠️ <b>Ссылка добавлена, но произошла ошибка при проверке!</b>\n\n"
            msg += f"📱 <b>Название:</b> {data['name']}\n"
            msg += f"🔗 <b>Ссылка:</b> <code>{data['link']}</code>\n"
            msg += f"📊 <b>Статус проверки:</b> ❌ Ошибка проверки\n"
            msg += f"🔧 <b>Детали ошибки:</b> {str(e)}\n"
            msg += f"\n⚠️ Приложение добавлено как активное."

            await check_msg.edit_text(msg, parse_mode='HTML')
        else:
            await check_msg.edit_text(
                "❌ Ошибка при добавлении ссылки в базу данных. "
                "Возможно, такая ссылка уже существует."
            )

        print(f"Ошибка при проверке ссылки при добавлении: {e}")

    await state.clear()


@router.message(RemoveLinkStates.waiting_for_indices)
async def process_remove_indices(message: Message, state: FSMContext, db: DatabaseManager):
    """Обработка удаления приложений по индексам"""
    try:
        # Парсим индексы
        indices_text = message.text.strip()
        indices = [int(x.strip()) for x in indices_text.split()]

        # Получаем сохраненный список ссылок
        data = await state.get_data()
        links = data.get('links', [])

        if not links:
            await message.answer("❌ Ошибка: список приложений не найден.")
            await state.clear()
            return

        # Проверяем валидность индексов
        invalid_indices = [i for i in indices if i < 1 or i > len(links)]
        if invalid_indices:
            await message.answer(
                f"❌ Неверные номера: {', '.join(map(str, invalid_indices))}\n"
                f"Доступные номера: 1-{len(links)}\n\n"
                "Попробуйте еще раз или отправьте /cancel для отмены."
            )
            return

        # Удаляем дубликаты и сортируем по убыванию (чтобы индексы не сбились)
        unique_indices = sorted(set(indices), reverse=True)

        # Удаляем приложения
        removed_apps = []
        failed_removals = []

        for index in unique_indices:
            link_to_remove = links[index - 1]  # Индекс с 0
            success = await db.remove_app_link(link_to_remove['link'])

            if success:
                removed_apps.append(f"{index}. {link_to_remove['name']}")
            else:
                failed_removals.append(f"{index}. {link_to_remove['name']}")

        # Формируем ответ
        response = ""

        if removed_apps:
            response += "✅ <b>Успешно удалены:</b>\n"
            response += "\n".join(removed_apps)

        if failed_removals:
            if response:
                response += "\n\n"
            response += "❌ <b>Не удалось удалить:</b>\n"
            response += "\n".join(failed_removals)

        if not response:
            response = "❌ Не удалось удалить ни одного приложения."

        await message.answer(response, parse_mode='HTML')

    except ValueError:
        await message.answer(
            "❌ Неверный формат. Отправьте номера через пробел (например: 1 3 5)\n\n"
            "Для отмены отправьте /cancel"
        )
        return
    except Exception as e:
        await message.answer("❌ Произошла ошибка при удалении приложений.")
        print(f"Ошибка при удалении: {e}")

    await state.clear()


@router.message(PromoteAdminStates.waiting_for_user)
async def process_promote_admin(message: Message, state: FSMContext, db: DatabaseManager):
    """Обработка назначения администратора"""
    try:
        user_id = None

        # Если сообщение переслано
        if message.forward_from:
            user_id = message.forward_from.id
            username = message.forward_from.username or "неизвестно"
            full_name = message.forward_from.full_name or "неизвестно"

        # Если отправлен ID числом
        elif message.text.strip().isdigit():
            user_id = int(message.text.strip())
            username = "неизвестно"
            full_name = "неизвестно"

        else:
            await message.answer(
                "❌ Неверный формат. Перешлите сообщение от пользователя "
                "или отправьте его Telegram ID (число).\n\n"
                "Для отмены отправьте /cancel"
            )
            return

        # Проверяем, не является ли пользователь уже админом/овнером
        current_role = await db.get_user_role(user_id)

        if current_role == UserRole.OWNER:
            await message.answer("❌ Этот пользователь уже является владельцем.")
            await state.clear()
            return

        if current_role == UserRole.ADMIN:
            await message.answer("❌ Этот пользователь уже является администратором.")
            await state.clear()
            return

        # Добавляем пользователя если его нет в базе
        if current_role is None:
            await db.add_user(user_id, username, full_name, UserRole.ADMIN)

            # Обновляем команды для нового администратора
            from bot_commands import BotCommandsManager
            commands_manager = BotCommandsManager(message.bot, db)
            await commands_manager.set_user_commands_by_role(user_id)

            await message.answer(
                f"✅ Пользователь {user_id} добавлен в базу и назначен администратором.\n"
                f"🔧 Команды администратора для него обновлены!"
            )
        else:
            # Обновляем роль существующего пользователя
            success = await db.update_user_role(user_id, UserRole.ADMIN)
            if success:
                # Обновляем команды для пользователя
                from bot_commands import BotCommandsManager
                commands_manager = BotCommandsManager(message.bot, db)
                await commands_manager.set_user_commands_by_role(user_id)

                await message.answer(
                    f"✅ Пользователь {user_id} назначен администратором.\n"
                    f"🔧 Команды администратора для него обновлены!"
                )
            else:
                await message.answer("❌ Ошибка при назначении администратора.")

    except ValueError:
        await message.answer(
            "❌ Неверный формат ID. Отправьте корректный Telegram ID (число).\n\n"
            "Для отмены отправьте /cancel"
        )
        return
    except Exception as e:
        await message.answer("❌ Произошла ошибка при назначении администратора.")
        print(f"Ошибка при назначении админа: {e}")

    await state.clear()


# ПОСЛЕДНИЙ обработчик для неизвестных сообщений
@router.message()
async def handle_unknown_message(message: Message, state: FSMContext):
    """Обработка неожиданных сообщений"""
    current_state = await state.get_state()

    if current_state:
        await message.answer(
            "❓ Неизвестная команда. Для отмены текущей операции отправьте /cancel"
        )
    else:
        await message.answer(
            "❓ Неизвестная команда. Используйте /start для просмотра доступных команд."
        )
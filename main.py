import calendar as pycalendar
from datetime import datetime, timedelta, date

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup
)
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters
)

from task_manager import TaskManager

TOKEN = "8605057444:AAF1cqhShwapr-aVT9CG6s2w05VTQ_ztNJA"

task_manager = TaskManager()

MAIN_MENU = ReplyKeyboardMarkup(
    [
        ["📋 Відкрити список"],
        ["📅 Цей тиждень", "🗓 Наступний тиждень"]
    ],
    resize_keyboard=True
)

LIST_MENU = ReplyKeyboardMarkup(
    [
        ["➕ Додати задачу", "🗑 Очистити список"],
        ["🏠 Головне меню"]
    ],
    resize_keyboard=True
)

DEADLINE_MENU = ReplyKeyboardMarkup(
    [
        ["⌨️ Ввести вручну", "📅 Вибрати в календарі"],
        ["⏭ Пропустити"]
    ],
    resize_keyboard=True
)


def format_deadline(deadline_iso):
    if not deadline_iso:
        return None

    try:
        return datetime.strptime(deadline_iso, "%Y-%m-%d").strftime("%d.%m.%Y")
    except ValueError:
        return deadline_iso


def parse_user_date(text):
    text = text.strip().lower()
    today = date.today()

    aliases = {
        "сьогодні": today,
        "сегодня": today,
        "today": today,
        "завтра": today + timedelta(days=1),
        "завтра.": today + timedelta(days=1),
        "tomorrow": today + timedelta(days=1),
    }

    if text in aliases:
        return aliases[text].strftime("%Y-%m-%d")

    formats = ["%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y"]
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    return None


def get_this_week_range():
    today = date.today()
    start = today - timedelta(days=today.weekday())
    end = start + timedelta(days=6)
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


def get_next_week_range():
    today = date.today()
    start_this_week = today - timedelta(days=today.weekday())
    start_next_week = start_this_week + timedelta(days=7)
    end_next_week = start_next_week + timedelta(days=6)
    return start_next_week.strftime("%Y-%m-%d"), end_next_week.strftime("%Y-%m-%d")


def build_task_text(task):
    task_id, title, category, deadline, completed = task

    lines = [f"<b>{title}</b>"]

    if category:
        lines.append(f"🏷 <b>Категорія:</b> {category}")

    formatted_deadline = format_deadline(deadline)
    if formatted_deadline:
        lines.append(f"⏰ <b>Дедлайн:</b> {formatted_deadline}")

    if completed:
        lines.append("✅ <b>Виконано</b>")

    return "\n".join(lines)


def build_task_keyboard(task_id, completed):
    toggle_text = "↩" if completed else "✔"

    keyboard = [[
        InlineKeyboardButton("🗑", callback_data=f"delete_{task_id}"),
        InlineKeyboardButton(toggle_text, callback_data=f"toggle_{task_id}")
    ]]

    return InlineKeyboardMarkup(keyboard)


def build_clear_confirm_keyboard():
    keyboard = [[
        InlineKeyboardButton("Так", callback_data="clear_all_yes"),
        InlineKeyboardButton("Ні", callback_data="clear_all_no")
    ]]
    return InlineKeyboardMarkup(keyboard)


def build_calendar_keyboard(year, month):
    keyboard = []

    month_title = f"{pycalendar.month_name[month]} {year}"
    keyboard.append([
        InlineKeyboardButton("◀", callback_data=f"cal_prev_{year}_{month}"),
        InlineKeyboardButton(month_title, callback_data="ignore"),
        InlineKeyboardButton("▶", callback_data=f"cal_next_{year}_{month}")
    ])

    keyboard.append([
        InlineKeyboardButton("Пн", callback_data="ignore"),
        InlineKeyboardButton("Вт", callback_data="ignore"),
        InlineKeyboardButton("Ср", callback_data="ignore"),
        InlineKeyboardButton("Чт", callback_data="ignore"),
        InlineKeyboardButton("Пт", callback_data="ignore"),
        InlineKeyboardButton("Сб", callback_data="ignore"),
        InlineKeyboardButton("Нд", callback_data="ignore")
    ])

    cal = pycalendar.Calendar(firstweekday=0)
    for week in cal.monthdayscalendar(year, month):
        row = []
        for day in week:
            if day == 0:
                row.append(InlineKeyboardButton(" ", callback_data="ignore"))
            else:
                selected_date = date(year, month, day).strftime("%Y-%m-%d")
                row.append(
                    InlineKeyboardButton(
                        str(day),
                        callback_data=f"cal_day_{selected_date}"
                    )
                )
        keyboard.append(row)

    keyboard.append([
        InlineKeyboardButton("Без дедлайну", callback_data="cal_skip")
    ])

    return InlineKeyboardMarkup(keyboard)


async def delete_previous_task_messages(context: ContextTypes.DEFAULT_TYPE, chat_id):
    message_ids = context.user_data.get("task_message_ids", [])
    header_id = context.user_data.get("task_header_message_id")
    clear_confirm_id = context.user_data.get("clear_confirm_message_id")

    for message_id in message_ids:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
        except Exception:
            pass

    if header_id:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=header_id)
        except Exception:
            pass

    if clear_confirm_id:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=clear_confirm_id)
        except Exception:
            pass

    context.user_data["task_message_ids"] = []
    context.user_data["task_header_message_id"] = None
    context.user_data["clear_confirm_message_id"] = None


async def send_tasks_view(update: Update, context: ContextTypes.DEFAULT_TYPE, view_type="all"):
    chat_id = update.effective_chat.id
    await delete_previous_task_messages(context, chat_id)

    if view_type == "all":
        tasks = task_manager.get_all_tasks()
        title = "📋 <b>Усі задачі</b>"
    elif view_type == "this_week":
        start_date, end_date = get_this_week_range()
        tasks = task_manager.get_tasks_between_dates(start_date, end_date)
        title = "📅 <b>Задачі на цей тиждень</b>"
    else:
        start_date, end_date = get_next_week_range()
        tasks = task_manager.get_tasks_between_dates(start_date, end_date)
        title = "🗓 <b>Задачі на наступний тиждень</b>"

    header = await update.message.reply_text(
        title,
        parse_mode="HTML",
        reply_markup=LIST_MENU
    )
    context.user_data["task_header_message_id"] = header.message_id
    context.user_data["current_view"] = view_type

    if not tasks:
        empty_msg = await update.message.reply_text(
            "Список задач порожній",
            reply_markup=LIST_MENU
        )
        context.user_data["task_message_ids"] = [empty_msg.message_id]
        return

    task_message_ids = []

    for task in tasks:
        task_id, title, category, deadline, completed = task

        msg = await update.message.reply_text(
            build_task_text(task),
            reply_markup=build_task_keyboard(task_id, completed),
            parse_mode="HTML"
        )
        task_message_ids.append(msg.message_id)

    context.user_data["task_message_ids"] = task_message_ids


async def finalize_task_creation_from_data(context: ContextTypes.DEFAULT_TYPE, chat_id):
    title = context.user_data["new_task"].get("title")
    category = context.user_data["new_task"].get("category")
    deadline = context.user_data["new_task"].get("deadline")

    task_manager.add_task(title, category, deadline)

    context.user_data["mode"] = None
    context.user_data["new_task"] = {}
    context.user_data["calendar_message_id"] = None

    await context.bot.send_message(
        chat_id=chat_id,
        text="Задачу додано ✅",
        reply_markup=LIST_MENU
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["mode"] = None
    context.user_data["new_task"] = {}
    context.user_data["task_message_ids"] = []
    context.user_data["task_header_message_id"] = None
    context.user_data["clear_confirm_message_id"] = None
    context.user_data["calendar_message_id"] = None
    context.user_data["current_view"] = "all"

    await update.message.reply_text(
        "Привіт 👋\nОбери дію:",
        reply_markup=MAIN_MENU
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    mode = context.user_data.get("mode")

    if text == "🏠 Головне меню":
        context.user_data["mode"] = None
        context.user_data["new_task"] = {}
        await update.message.reply_text("Головне меню", reply_markup=MAIN_MENU)
        return

    if text == "📋 Відкрити список":
        await send_tasks_view(update, context, "all")
        return

    if text == "📅 Цей тиждень":
        await send_tasks_view(update, context, "this_week")
        return

    if text == "🗓 Наступний тиждень":
        await send_tasks_view(update, context, "next_week")
        return

    if text == "🗑 Очистити список":
        confirm_message = await update.message.reply_text(
            "Точно очистити весь список?",
            reply_markup=build_clear_confirm_keyboard()
        )
        context.user_data["clear_confirm_message_id"] = confirm_message.message_id
        return

    if text == "➕ Додати задачу":
        context.user_data["mode"] = "add_title"
        context.user_data["new_task"] = {}
        await update.message.reply_text("Напиши текст задачі:", reply_markup=LIST_MENU)
        return

    if mode == "add_title":
        context.user_data["new_task"]["title"] = text
        context.user_data["mode"] = "add_category"
        await update.message.reply_text(
            "Напиши категорію задачі\n"
            "Наприклад: навчання, робота, спорт\n"
            "Або введи - щоб пропустити",
            reply_markup=LIST_MENU
        )
        return

    if mode == "add_category":
        context.user_data["new_task"]["category"] = None if text == "-" else text
        context.user_data["mode"] = "add_deadline_method"
        await update.message.reply_text(
            "Обери спосіб додавання дедлайну:",
            reply_markup=DEADLINE_MENU
        )
        return

    if mode == "add_deadline_method":
        if text == "⏭ Пропустити":
            context.user_data["new_task"]["deadline"] = None
            await finalize_task_creation_from_data(context, update.effective_chat.id)
            return

        if text == "⌨️ Ввести вручну":
            context.user_data["mode"] = "add_deadline_manual"
            await update.message.reply_text(
                "Введи дату дедлайну\n"
                "Формат: 25.05.2025\n"
                "Також можна: сьогодні, завтра"
            )
            return

        if text == "📅 Вибрати в календарі":
            context.user_data["mode"] = "add_deadline_calendar"
            today = date.today()
            calendar_message = await update.message.reply_text(
                "Обери дату дедлайну:",
                reply_markup=build_calendar_keyboard(today.year, today.month)
            )
            context.user_data["calendar_message_id"] = calendar_message.message_id
            return

        await update.message.reply_text("Обери одну з кнопок нижче.", reply_markup=DEADLINE_MENU)
        return

    if mode == "add_deadline_manual":
        parsed = parse_user_date(text)

        if not parsed:
            await update.message.reply_text(
                "Невірний формат дати.\n"
                "Спробуй так: 25.05.2025\n"
                "Або: сьогодні / завтра"
            )
            return

        context.user_data["new_task"]["deadline"] = parsed
        await finalize_task_creation_from_data(context, update.effective_chat.id)
        return


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data

    if data == "ignore":
        return

    if data == "clear_all_yes":
        task_manager.clear_all_tasks()

        clear_confirm_id = context.user_data.get("clear_confirm_message_id")
        if clear_confirm_id:
            try:
                await context.bot.delete_message(
                    chat_id=query.message.chat_id,
                    message_id=clear_confirm_id
                )
            except Exception:
                pass

        await delete_previous_task_messages(context, query.message.chat_id)

        done_msg = await context.bot.send_message(
            chat_id=query.message.chat_id,
            text="Список очищено 🗑",
            reply_markup=LIST_MENU
        )
        context.user_data["task_message_ids"] = [done_msg.message_id]
        context.user_data["clear_confirm_message_id"] = None
        return

    if data == "clear_all_no":
        try:
            await query.message.delete()
        except Exception:
            pass
        context.user_data["clear_confirm_message_id"] = None
        return

    if data.startswith("delete_"):
        task_id = int(data.split("_")[1])
        task_manager.delete_task(task_id)
        try:
            await query.message.delete()
        except Exception:
            pass
        return

    if data.startswith("toggle_"):
        task_id = int(data.split("_")[1])
        task_manager.toggle_task(task_id)

        updated_task = task_manager.get_task_by_id(task_id)

        if updated_task is None:
            try:
                await query.message.delete()
            except Exception:
                pass
            return

        _, title, category, deadline, completed = updated_task

        await query.message.edit_text(
            build_task_text(updated_task),
            reply_markup=build_task_keyboard(task_id, completed),
            parse_mode="HTML"
        )
        return

    if data == "cal_skip":
        context.user_data["new_task"]["deadline"] = None
        try:
            await query.message.edit_text("Дедлайн пропущено")
        except Exception:
            pass
        await finalize_task_creation_from_data(context, query.message.chat_id)
        return

    if data.startswith("cal_prev_"):
        _, _, year, month = data.split("_")
        year = int(year)
        month = int(month)

        if month == 1:
            month = 12
            year -= 1
        else:
            month -= 1

        await query.message.edit_reply_markup(
            reply_markup=build_calendar_keyboard(year, month)
        )
        return

    if data.startswith("cal_next_"):
        _, _, year, month = data.split("_")
        year = int(year)
        month = int(month)

        if month == 12:
            month = 1
            year += 1
        else:
            month += 1

        await query.message.edit_reply_markup(
            reply_markup=build_calendar_keyboard(year, month)
        )
        return

    if data.startswith("cal_day_"):
        selected_date = data.replace("cal_day_", "")
        context.user_data["new_task"]["deadline"] = selected_date

        try:
            await query.message.edit_text(
                f"Обрано дедлайн: {format_deadline(selected_date)}"
            )
        except Exception:
            pass

        await finalize_task_creation_from_data(context, query.message.chat_id)
        return


def main():
    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(CallbackQueryHandler(button_handler))

    print("Бот запущений...")
    app.run_polling()


if __name__ == "__main__":
    main()
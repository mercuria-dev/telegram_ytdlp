# - *- coding: utf- 8 - *-
"""Bot texts in every supported language.

The language of the user being served lives in a ContextVar: the i18n
middleware sets it for each update, so `t("key")` anywhere down the call
chain (keyboards, download threads started with a copied context) speaks
that user's language without passing it around.

users.lang in the database:
  NULL - user from before languages existed: set from Telegram's
         language_code the first time they show up;
  ''   - new user who hasn't picked a language yet (/start asks);
  'en' / 'ru' - chosen language.
"""
from __future__ import annotations

from contextvars import ContextVar

LANGS = ("en", "ru")
DEFAULT_LANG = "en"
LANG_NAMES = {"en": "🇬🇧 English", "ru": "🇷🇺 Русский"}

# Telegram clients in these languages get Russian by default.
_RU_CODES = ("ru", "be", "kk", "uk")

_current: ContextVar[str] = ContextVar("bot_lang", default=DEFAULT_LANG)
_cache: dict[int, str] = {}


def guess_lang(language_code: str | None) -> str:
    code = (language_code or "").lower().split("-")[0]
    return "ru" if code in _RU_CODES else DEFAULT_LANG


def normalize(lang: str | None) -> str:
    return lang if lang in LANGS else DEFAULT_LANG


def set_current(lang: str | None):
    return _current.set(normalize(lang))


def reset_current(token) -> None:
    try:
        _current.reset(token)
    except Exception:
        pass


def current() -> str:
    return _current.get()


def t(key: str, lang: str | None = None, **kwargs) -> str:
    lang = normalize(lang or _current.get())
    text = TEXTS[lang].get(key)
    if text is None:
        text = TEXTS[DEFAULT_LANG].get(key, key)
    return text.format(**kwargs) if kwargs else text


# ------------------------------------------------------------ stored language

_DB = None


def _db():
    global _DB
    if _DB is None:
        from modules.database import DataBase
        _DB = DataBase()
    return _DB


def resolve_user(user) -> str:
    """Language for this Telegram user, migrating legacy users on the way."""
    uid = getattr(user, "id", None)
    if uid is None:
        return DEFAULT_LANG
    if uid in _cache:
        return _cache[uid]
    guessed = guess_lang(getattr(user, "language_code", None))
    try:
        row = _db().get_lang_row(uid)
    except Exception:
        return guessed
    if row is None:
        return guessed
    stored = row[0]
    if stored is None:
        # Existing user from before languages: follow their Telegram language.
        set_user_lang(uid, guessed)
        return guessed
    if stored in LANGS:
        _cache[uid] = stored
        return stored
    return guessed  # '' - not chosen yet


def needs_choice(user_id: int) -> bool:
    """True for a new user who hasn't picked a language yet."""
    if user_id in _cache:
        return False
    try:
        row = _db().get_lang_row(user_id)
    except Exception:
        return False
    return bool(row) and row[0] == ""


def set_user_lang(user_id: int, lang: str) -> None:
    lang = normalize(lang)
    _db().set_lang(user_id, lang)
    _cache[user_id] = lang


def user_lang(user_id: int) -> str:
    """Stored language of someone who isn't the current sender (notices)."""
    if user_id in _cache:
        return _cache[user_id]
    try:
        row = _db().get_lang_row(user_id)
    except Exception:
        return DEFAULT_LANG
    return normalize(row[0] if row else None)


# Reasons returned by the database layer, mapped to text keys.
REASON_KEYS = {
    "Payment not found": "payment_not_found",
    "Already refunded": "already_refunded",
    "Database error": "database_error",
}


def reason(text: str) -> str:
    key = REASON_KEYS.get(text)
    return t(key) if key else text


TEXTS: dict[str, dict[str, str]] = {
    "en": {
        # language / settings
        "choose_lang": "🌐 Choose the bot language\nВыберите язык бота",
        "lang_saved": "Language: English",
        "settings_text": "⚙️ <b>Settings</b>\n\nBot language: <b>{lang}</b>\nTap a button to change it.",
        "btn_settings": "Settings",

        # start
        "start_msg": (
            "<tg-emoji emoji-id=\"5373230968943420212\">⭐</tg-emoji> Good Day!\n"
            "This is an <a href=\"https://github.com/mercuria-dev/telegram_ytdlp\">open-source video downloader</a> on telegram\n"
            "This bot can download:\n\n"
            "Photos and videos from Instagram and TikTok.\n"
            "Videos (with quality selection) and audio (in the best quality) from YouTube.\n"
            "Music from SoundCloud.\n"
            "\n"
            "Paid downloads are billed in Telegram Stars. Optionally top up a balance with "
            "/balance and they get charged from it automatically instead. "
            "If a download fails, the stars come back either way.\n"
            "\n"
            "Language and other options: /settings\n"
            "\n"
            "If you want to support the project, you can donate via Crypto Bot.\n"
            "Press the button below.\n"
        ),
        "link_invalid": "Link is invalid or expired.",

        # common buttons
        "btn_balance": "My balance",
        "btn_donate": "Donate (Crypto Bot)",
        "btn_admin": "Admin panel",
        "btn_close": "Close",
        "btn_cancel": "Cancel",
        "btn_back": "Back",
        "btn_yes": "Yes",
        "btn_no": "No",
        "btn_check_sub": "Check subscription",
        "channel_n": "Channel {n}",
        "btn_cancel_download": "Cancel download",
        "btn_refund": "🔄 Refund {amount}⭐",
        "btn_open_bot": "Open bot to download",

        # admin panel buttons
        "btn_adm_mail": "Broadcast",
        "btn_adm_balance": "Set balance",
        "btn_adm_ban": "Ban user",
        "btn_adm_refund": "Refund",
        "btn_adm_stats": "Stats",

        # formats / chapters
        "audio": "Audio",
        "video": "video",
        "split_toggle": "{mark} Split into chapters ({count})",
        "chapter_n": "Chapter {n}",
        "ch_too_big": "too big",
        "ch_clear": "Clear selection",
        "ch_all": "Select all",
        "ch_download": "Download {n}{total}",
        "ch_pick": "Pick chapters to download",
        "split_hint": "Now pick a quality, then the chapters",
        "choose_chapters": "{note}: choose chapters",
        "ch_big_alert": "This chapter is about {size}, over the {limit} limit. Go back and pick a lower quality.",
        "pick_one_chapter": "Pick at least one chapter",
        "downloading_chapters": "Downloading {n} chapter(s)...",

        # subscription
        "sub_prompt_group": "{mention}, to download videos here, please subscribe to the channel.",
        "sub_prompt": "To download videos, please subscribe to the channel.",
        "sub_confirmed_group": "Subscription confirmed. Send the link or tap the quality again.",
        "sub_needed_group": "Subscribe to the channel to download here",
        "sub_needed": "Subscribe to the channel to use the bot",
        "sub_check_failed": "Failed to check subscription. Please try again later.",

        # balance
        "paid_from_balance": "Paid {amount} ⭐ from balance.\nBalance left: {balance} ⭐",
        "balance_text": (
            "{gem} <b>Your balance: {balance} ⭐</b>\n"
            "\n"
            "The balance is optional. When it covers the price, a paid download is "
            "charged from it automatically — no invoice to confirm each time. "
            "Otherwise you just pay for that one download with Stars as usual.\n"
            "If a download fails or you cancel it, the stars are returned.\n"
            "\n"
            "Choose how many stars to add:"
        ),
        "balance_disabled": "Balance is disabled",
        "invalid_amount": "Invalid amount",
        "topup_title": "Top up {amount} ⭐",
        "topup_desc": "Add {amount} ⭐ to your balance in this bot. Paid downloads are then charged automatically.",
        "invoice_sent_pm": "Invoice sent to you in a private message.",
        "invoice_failed_here": "Couldn't create invoice here. Open the bot in PM and use /balance.",
        "topup_invalid": "Top-up failed: invalid amount. Contact the admin.",
        "topup_done": (
            "Balance topped up by {amount} ⭐ ✅\n"
            "Your balance: {balance} ⭐\n\n"
            "Just send a link — paid downloads are now charged from the balance."
        ),
        "balance_topped_by_admin": "Your balance was topped up by {amount} ⭐.\nBalance: {balance} ⭐",
        "balance_reduced_by_admin": "Your balance was reduced by {amount} ⭐.\nBalance: {balance} ⭐",
        "balance_set_by_admin": "Your balance was updated by an admin.\nBalance: {balance} ⭐",

        # payments
        "svc_download": "{service} download",
        "svc_audio": "{service} Audio",
        "yt_audio_item": "YouTube Audio",
        "yt_chapters_item": " • {n} chapters",
        "pay_to_download": "Pay {price} ⭐ to download",
        "invoice_failed": "Couldn't create invoice. Please try again later.",
        "invoice_failed_pm": "Couldn't create invoice. Open the bot in PM and try again.",
        "order_lost": (
            "Couldn't find your order, so {amount} ⭐ were added to your balance.\n"
            "Your balance: {balance} ⭐\n\nPlease send the link again."
        ),
        "payment_received": "Payment received ✅\nStarting download...",
        "payment_error_refund": "Payment processing error. You can request a refund.",
        "payment_error": "Payment processing error. Please try again.",
        "payment_not_found": "Payment not found",
        "already_refunded": "Already refunded",
        "database_error": "Database error",
        "no_charge_id": "Payment has no Telegram charge id",
        "topup_no_amount": "Top-up has no recorded amount",
        "topup_spent": "Balance is only {balance} ⭐ — the {amount} ⭐ top-up has already been spent and can't be refunded.",
        "refund_failed": "Couldn't refund ⭐. Please try again later.",
        "refund_done_admin": "Refund completed ✅\nPayment ID: {pid}\nUser ID: {uid}",
        "refund_done": "Refund completed ✅",
        "refunded_to_balance": "Refunded to balance ✅\nYour balance: {balance} ⭐",
        "invalid_request": "Invalid request",
        "not_your_payment": "This is not your payment",

        # downloads (main)
        "send_link_again": "Send me link again",
        "wait_download": "Wait while your video is downloading",
        "too_large": "File is too large. Try another",
        "download_started": "Download started...",
        "playlist_ignored": "Please send a direct video link without the list= parameter (playlists are ignored).",
        "playlist_ignored_private": "YouTube playlist/mix links are ignored. Please send a direct link like https://youtube.com/watch?v=ID without list=.",
        "live_restricted": "Live streams are restricted!",
        "premium_note_paid": "\n\nNote: This video is age-restricted (18+) or has limited access on YouTube and is only accessible with cookies. All download options require {price} ⭐.",
        "premium_note": "\n\nNote: This video is age-restricted (18+) or has limited access on YouTube and is only accessible with cookies.",
        "no_active_downloads": "You have no active downloads to cancel.",
        "select_cancel": "Select a download to cancel:",
        "dl_not_found": "Download not found or already finished.",
        "not_your_download": "You cannot cancel someone else's download.",
        "download_canceled": "Download canceled.",
        "cancel_failed": "Failed to cancel download: {error}",
        "cancel_error": "An error occurred while canceling the download.",
        "interrupted": "Your download was interrupted when the bot restarted.{note}",

        # inline
        "inline_paste_title": "Paste a link to download",
        "inline_paste_desc": "Example: https://youtube.com/watch?v=... or other supported link",
        "inline_tap": "Tap the button below to open the bot and choose quality.",

        # downloader
        "dl_starting": (
            "{rocket} Starting download...\n\n"
            "Link: {link}...\n\n"
            "You can cancel the download if you selected the wrong link."
        ),
        "refund_to_balance": "\n\n↩️ {amount} ⭐ refunded to your balance. Balance: {balance} ⭐",
        "refund_auto_failed": "\n\n⚠️ Couldn't refund {amount} ⭐ automatically ({reason}). Please contact the admin.",
        "refund_to_tg": "\n\n↩️ {amount} ⭐ refunded to Telegram.",
        "dl_failed_attempts": "Download failed after {n} attempts: {error}",
        "send_failed": "Send failed: {error}",
        "dl_error": "Download error: {error}",
        "dl_cancelled": "Download cancelled.",
        "dl_failed": "Download failed: {error}",
        "dl_incomplete": "Download didn't complete.{note}",
        "dl_cancelled_user": "Download cancelled by user.",
        "dl_error_status": "Download error: {error}",
        "dl_done_sending": "Download finished. Sending the file...",
        "dl_chapter_status": "Downloading chapter {idx}/{total}: {title}",
        "ch_dl_failed": "{title} (download failed: {reason})",
        "ch_over_limit": "{title} ({size} — over the {limit} limit)",
        "ch_send_failed": "{title} (send failed)",
        "ch_partial": "Sent {sent} of {total} chapters. Not sent:\n{lines}",
        "pid_not_found": "PID not found",
        "no_permission_kill": "No permission to terminate process",
        "cancel_success": "Download cancelled successfully",
        "already_terminated": "Process already terminated",
        "cancel_proc_failed": "Failed to cancel process: {error}",
        "cancel_proc_error": "Error cancelling download: {error}",

        # admin
        "no_rights": "No rights",
        "admin_panel": (
            "{icon} <b>Admin panel</b>\n\n"
            "Broadcast — send a message to every user.\n"
            "Set balance — overwrite someone's star balance.\n"
            "Ban user — ban them in the channel.\n"
            "Refund — refund a Stars payment by id.\n"
            "Stats — bot counters."
        ),
        "admin_stats": (
            "{icon} <b>Stats</b>\n\n"
            "Users: <b>{users}</b>\n"
            "Downloading now: <b>{working}</b> (active jobs: {active_downloads})\n\n"
            "Balance holders: <b>{holders}</b>\n"
            "Stars on balances: <b>{balance_total} ⭐</b>\n\n"
            "Payments: <b>{payments}</b> (refunded: {refunded})\n"
            "Stars kept: <b>{stars_paid} ⭐</b>"
        ),
        "adm_mail_prompt": "Send the message to broadcast — text, photo, video or animation.\nFormatting is preserved.",
        "adm_balance_prompt": (
            "{icon} <b>Set balance</b>\n\n"
            "Send: <code>user_id amount</code>\n"
            "Example: <code>123456789 500</code>\n\n"
            "The balance is set to exactly that value (not added).\n"
            "Send <code>user_id</code> alone to just look it up."
        ),
        "adm_ban_prompt": "{icon} <b>Ban user</b>\n\nSend the <code>user_id</code> to ban in the channel.",
        "adm_refund_prompt": "↩️ <b>Refund</b>\n\nSend a <code>payment_id</code> or a <code>charge_id</code>.",
        "cancelled": "Cancelled.",
        "adm_balance_hint": "Send <code>user_id amount</code>, or <code>user_id</code> to look it up.",
        "adm_user_balance": "User <code>{uid}</code>\nBalance: <b>{balance} ⭐</b>",
        "adm_amount_nan": "The amount must be a number.",
        "adm_amount_negative": "The amount can't be negative.",
        "adm_balance_failed": "Couldn't update the balance. Check the logs.",
        "adm_balance_set": "{icon} Balance of <code>{uid}</code>: {before} ⭐ → <b>{balance} ⭐</b>",
        "adm_uid_numeric": "Send a numeric <code>user_id</code>.",
        "adm_no_channel": "CHANNEL_ID isn't configured, nothing to ban from.",
        "adm_user_banned": "{icon} User <code>{uid}</code> banned.",
        "adm_ban_failed": "Ban failed: {error}",
        "adm_refund_hint": "Send a payment id or charge id.",
        "addbalance_usage": "Usage: <code>/addbalance user_id amount</code>",
        "addbalance_nan": "user_id and amount must be numbers",
        "balance_now": "Balance of <code>{uid}</code> is now {balance} ⭐",
        "getbalance_usage": "Usage: <code>/getbalance user_id</code>",
        "uid_nan": "user_id must be a number",
        "balance_of": "Balance of <code>{uid}</code>: {balance} ⭐",
        "dorefund_usage": "Usage: <code>/dorefund payment_id_or_charge_id</code>",
        "mail_start": "Send a message to forward to all users\n/cancel to cancel.",
        "mail_denied": "{icon} Denied!",
        "mail_confirm": "Send message to all users?",
        "mail_canceled": "Canceled",
        "mail_result": "Success: {success}\nBad: {bad}",
        "user_banned": "User <code>{uid}</code> banned",
        "banned": "Banned",
        "ban_failed": "Ban failed",
    },
    "ru": {
        "choose_lang": "🌐 Выберите язык бота\nChoose the bot language",
        "lang_saved": "Язык: русский",
        "settings_text": "⚙️ <b>Настройки</b>\n\nЯзык бота: <b>{lang}</b>\nНажмите кнопку, чтобы сменить.",
        "btn_settings": "Настройки",

        "start_msg": (
            "<tg-emoji emoji-id=\"5373230968943420212\">⭐</tg-emoji> Добрый день!\n"
            "Это <a href=\"https://github.com/mercuria-dev/telegram_ytdlp\">загрузчик видео с открытым исходным кодом</a> в Telegram\n"
            "Бот умеет скачивать:\n\n"
            "Фото и видео из Instagram и TikTok.\n"
            "Видео (с выбором качества) и аудио (в лучшем качестве) с YouTube.\n"
            "Музыку с SoundCloud.\n"
            "\n"
            "Платные загрузки оплачиваются Telegram Stars. Можно пополнить баланс через "
            "/balance — тогда оплата будет списываться с него автоматически. "
            "Если загрузка не удалась, звёзды вернутся в любом случае.\n"
            "\n"
            "Язык и другие настройки: /settings\n"
            "\n"
            "Если хотите поддержать проект, можно задонатить через Crypto Bot.\n"
            "Нажмите кнопку ниже.\n"
        ),
        "link_invalid": "Ссылка недействительна или устарела.",

        "btn_balance": "Мой баланс",
        "btn_donate": "Поддержать (Crypto Bot)",
        "btn_admin": "Админ-панель",
        "btn_close": "Закрыть",
        "btn_cancel": "Отмена",
        "btn_back": "Назад",
        "btn_yes": "Да",
        "btn_no": "Нет",
        "btn_check_sub": "Проверить подписку",
        "channel_n": "Канал {n}",
        "btn_cancel_download": "Отменить загрузку",
        "btn_refund": "🔄 Вернуть {amount}⭐",
        "btn_open_bot": "Открыть бота для загрузки",

        "btn_adm_mail": "Рассылка",
        "btn_adm_balance": "Изменить баланс",
        "btn_adm_ban": "Забанить",
        "btn_adm_refund": "Возврат",
        "btn_adm_stats": "Статистика",

        "audio": "Аудио",
        "video": "видео",
        "split_toggle": "{mark} Разбить на главы ({count})",
        "chapter_n": "Глава {n}",
        "ch_too_big": "слишком большая",
        "ch_clear": "Снять выбор",
        "ch_all": "Выбрать все",
        "ch_download": "Скачать {n}{total}",
        "ch_pick": "Выберите главы для загрузки",
        "split_hint": "Теперь выберите качество, а затем главы",
        "choose_chapters": "{note}: выберите главы",
        "ch_big_alert": "Эта глава весит около {size} — больше лимита {limit}. Вернитесь и выберите качество пониже.",
        "pick_one_chapter": "Выберите хотя бы одну главу",
        "downloading_chapters": "Скачиваю глав: {n}...",

        "sub_prompt_group": "{mention}, чтобы скачивать видео здесь, подпишитесь на канал.",
        "sub_prompt": "Чтобы скачивать видео, подпишитесь на канал.",
        "sub_confirmed_group": "Подписка подтверждена. Отправьте ссылку или снова нажмите на качество.",
        "sub_needed_group": "Подпишитесь на канал, чтобы скачивать здесь",
        "sub_needed": "Подпишитесь на канал, чтобы пользоваться ботом",
        "sub_check_failed": "Не удалось проверить подписку. Попробуйте позже.",

        "paid_from_balance": "Оплачено {amount} ⭐ с баланса.\nОстаток: {balance} ⭐",
        "balance_text": (
            "{gem} <b>Ваш баланс: {balance} ⭐</b>\n"
            "\n"
            "Баланс необязателен. Если его хватает, платная загрузка оплачивается "
            "с него автоматически — без подтверждения счёта каждый раз. "
            "Иначе вы просто оплачиваете эту загрузку звёздами как обычно.\n"
            "Если загрузка не удалась или вы её отменили, звёзды возвращаются.\n"
            "\n"
            "Выберите, сколько звёзд добавить:"
        ),
        "balance_disabled": "Баланс отключён",
        "invalid_amount": "Неверная сумма",
        "topup_title": "Пополнение на {amount} ⭐",
        "topup_desc": "Пополнить баланс в этом боте на {amount} ⭐. Платные загрузки будут списываться автоматически.",
        "invoice_sent_pm": "Счёт отправлен вам в личные сообщения.",
        "invoice_failed_here": "Не удалось выставить счёт здесь. Откройте бота в личке и используйте /balance.",
        "topup_invalid": "Пополнение не удалось: неверная сумма. Свяжитесь с администратором.",
        "topup_done": (
            "Баланс пополнен на {amount} ⭐ ✅\n"
            "Ваш баланс: {balance} ⭐\n\n"
            "Просто отправьте ссылку — платные загрузки теперь списываются с баланса."
        ),
        "balance_topped_by_admin": "Ваш баланс пополнен на {amount} ⭐.\nБаланс: {balance} ⭐",
        "balance_reduced_by_admin": "Ваш баланс уменьшен на {amount} ⭐.\nБаланс: {balance} ⭐",
        "balance_set_by_admin": "Администратор изменил ваш баланс.\nБаланс: {balance} ⭐",

        "svc_download": "Загрузка {service}",
        "svc_audio": "{service} — аудио",
        "yt_audio_item": "YouTube — аудио",
        "yt_chapters_item": " • глав: {n}",
        "pay_to_download": "Оплатите {price} ⭐ для загрузки",
        "invoice_failed": "Не удалось выставить счёт. Попробуйте позже.",
        "invoice_failed_pm": "Не удалось выставить счёт. Откройте бота в личке и попробуйте снова.",
        "order_lost": (
            "Не удалось найти ваш заказ, поэтому {amount} ⭐ зачислены на баланс.\n"
            "Ваш баланс: {balance} ⭐\n\nОтправьте ссылку ещё раз."
        ),
        "payment_received": "Оплата получена ✅\nНачинаю загрузку...",
        "payment_error_refund": "Ошибка обработки платежа. Вы можете запросить возврат.",
        "payment_error": "Ошибка обработки платежа. Попробуйте снова.",
        "payment_not_found": "Платёж не найден",
        "already_refunded": "Уже возвращено",
        "database_error": "Ошибка базы данных",
        "no_charge_id": "У платежа нет Telegram charge id",
        "topup_no_amount": "У пополнения не записана сумма",
        "topup_spent": "На балансе только {balance} ⭐ — пополнение на {amount} ⭐ уже потрачено и не может быть возвращено.",
        "refund_failed": "Не удалось вернуть ⭐. Попробуйте позже.",
        "refund_done_admin": "Возврат выполнен ✅\nID платежа: {pid}\nID пользователя: {uid}",
        "refund_done": "Возврат выполнен ✅",
        "refunded_to_balance": "Возвращено на баланс ✅\nВаш баланс: {balance} ⭐",
        "invalid_request": "Неверный запрос",
        "not_your_payment": "Это не ваш платёж",

        "send_link_again": "Отправьте ссылку ещё раз",
        "wait_download": "Подождите, пока скачивается ваше видео",
        "too_large": "Файл слишком большой. Выберите другой",
        "download_started": "Загрузка началась...",
        "playlist_ignored": "Отправьте прямую ссылку на видео без параметра list= (плейлисты игнорируются).",
        "playlist_ignored_private": "Ссылки на плейлисты/миксы YouTube игнорируются. Отправьте прямую ссылку вида https://youtube.com/watch?v=ID без list=.",
        "live_restricted": "Прямые трансляции не поддерживаются!",
        "premium_note_paid": "\n\nВнимание: у видео ограничение по возрасту (18+) или ограниченный доступ на YouTube, оно доступно только с cookies. Любой вариант загрузки стоит {price} ⭐.",
        "premium_note": "\n\nВнимание: у видео ограничение по возрасту (18+) или ограниченный доступ на YouTube, оно доступно только с cookies.",
        "no_active_downloads": "У вас нет активных загрузок для отмены.",
        "select_cancel": "Выберите загрузку для отмены:",
        "dl_not_found": "Загрузка не найдена или уже завершена.",
        "not_your_download": "Нельзя отменить чужую загрузку.",
        "download_canceled": "Загрузка отменена.",
        "cancel_failed": "Не удалось отменить загрузку: {error}",
        "cancel_error": "Произошла ошибка при отмене загрузки.",
        "interrupted": "Ваша загрузка прервалась из-за перезапуска бота.{note}",

        "inline_paste_title": "Вставьте ссылку для загрузки",
        "inline_paste_desc": "Например: https://youtube.com/watch?v=... или другая поддерживаемая ссылка",
        "inline_tap": "Нажмите кнопку ниже, чтобы открыть бота и выбрать качество.",

        "dl_starting": (
            "{rocket} Начинаю загрузку...\n\n"
            "Ссылка: {link}...\n\n"
            "Если выбрали не ту ссылку, загрузку можно отменить."
        ),
        "refund_to_balance": "\n\n↩️ {amount} ⭐ возвращены на баланс. Баланс: {balance} ⭐",
        "refund_auto_failed": "\n\n⚠️ Не удалось автоматически вернуть {amount} ⭐ ({reason}). Свяжитесь с администратором.",
        "refund_to_tg": "\n\n↩️ {amount} ⭐ возвращены в Telegram.",
        "dl_failed_attempts": "Не удалось скачать после {n} попыток: {error}",
        "send_failed": "Не удалось отправить: {error}",
        "dl_error": "Ошибка загрузки: {error}",
        "dl_cancelled": "Загрузка отменена.",
        "dl_failed": "Загрузка не удалась: {error}",
        "dl_incomplete": "Загрузка не завершилась.{note}",
        "dl_cancelled_user": "Загрузка отменена пользователем.",
        "dl_error_status": "Ошибка загрузки: {error}",
        "dl_done_sending": "Загрузка завершена. Отправляю файл...",
        "dl_chapter_status": "Скачиваю главу {idx}/{total}: {title}",
        "ch_dl_failed": "{title} (ошибка загрузки: {reason})",
        "ch_over_limit": "{title} ({size} — больше лимита {limit})",
        "ch_send_failed": "{title} (не удалось отправить)",
        "ch_partial": "Отправлено глав: {sent} из {total}. Не отправлены:\n{lines}",
        "pid_not_found": "PID не найден",
        "no_permission_kill": "Нет прав на завершение процесса",
        "cancel_success": "Загрузка успешно отменена",
        "already_terminated": "Процесс уже завершён",
        "cancel_proc_failed": "Не удалось завершить процесс: {error}",
        "cancel_proc_error": "Ошибка отмены загрузки: {error}",

        "no_rights": "Нет прав",
        "admin_panel": (
            "{icon} <b>Админ-панель</b>\n\n"
            "Рассылка — отправить сообщение всем пользователям.\n"
            "Изменить баланс — задать баланс звёзд пользователя.\n"
            "Забанить — забанить пользователя в канале.\n"
            "Возврат — вернуть платёж Stars по id.\n"
            "Статистика — счётчики бота."
        ),
        "admin_stats": (
            "{icon} <b>Статистика</b>\n\n"
            "Пользователей: <b>{users}</b>\n"
            "Скачивают сейчас: <b>{working}</b> (активных задач: {active_downloads})\n\n"
            "С балансом: <b>{holders}</b>\n"
            "Звёзд на балансах: <b>{balance_total} ⭐</b>\n\n"
            "Платежей: <b>{payments}</b> (возвращено: {refunded})\n"
            "Звёзд получено: <b>{stars_paid} ⭐</b>"
        ),
        "adm_mail_prompt": "Отправьте сообщение для рассылки — текст, фото, видео или анимацию.\nФорматирование сохранится.",
        "adm_balance_prompt": (
            "{icon} <b>Изменить баланс</b>\n\n"
            "Отправьте: <code>user_id сумма</code>\n"
            "Пример: <code>123456789 500</code>\n\n"
            "Баланс будет установлен ровно в это значение (не прибавлен).\n"
            "Отправьте только <code>user_id</code>, чтобы посмотреть баланс."
        ),
        "adm_ban_prompt": "{icon} <b>Забанить</b>\n\nОтправьте <code>user_id</code> для бана в канале.",
        "adm_refund_prompt": "↩️ <b>Возврат</b>\n\nОтправьте <code>payment_id</code> или <code>charge_id</code>.",
        "cancelled": "Отменено.",
        "adm_balance_hint": "Отправьте <code>user_id сумма</code> или <code>user_id</code>, чтобы посмотреть баланс.",
        "adm_user_balance": "Пользователь <code>{uid}</code>\nБаланс: <b>{balance} ⭐</b>",
        "adm_amount_nan": "Сумма должна быть числом.",
        "adm_amount_negative": "Сумма не может быть отрицательной.",
        "adm_balance_failed": "Не удалось изменить баланс. Проверьте логи.",
        "adm_balance_set": "{icon} Баланс <code>{uid}</code>: {before} ⭐ → <b>{balance} ⭐</b>",
        "adm_uid_numeric": "Отправьте числовой <code>user_id</code>.",
        "adm_no_channel": "CHANNEL_ID не настроен, банить негде.",
        "adm_user_banned": "{icon} Пользователь <code>{uid}</code> забанен.",
        "adm_ban_failed": "Не удалось забанить: {error}",
        "adm_refund_hint": "Отправьте payment id или charge id.",
        "addbalance_usage": "Использование: <code>/addbalance user_id сумма</code>",
        "addbalance_nan": "user_id и сумма должны быть числами",
        "balance_now": "Баланс <code>{uid}</code> теперь {balance} ⭐",
        "getbalance_usage": "Использование: <code>/getbalance user_id</code>",
        "uid_nan": "user_id должен быть числом",
        "balance_of": "Баланс <code>{uid}</code>: {balance} ⭐",
        "dorefund_usage": "Использование: <code>/dorefund payment_id_или_charge_id</code>",
        "mail_start": "Отправьте сообщение для рассылки всем пользователям\n/cancel — отмена.",
        "mail_denied": "{icon} Отменено!",
        "mail_confirm": "Отправить сообщение всем пользователям?",
        "mail_canceled": "Отменено",
        "mail_result": "Успешно: {success}\nОшибок: {bad}",
        "user_banned": "Пользователь <code>{uid}</code> забанен",
        "banned": "Забанен",
        "ban_failed": "Не удалось забанить",
    },
}

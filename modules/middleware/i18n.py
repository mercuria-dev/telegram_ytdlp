# - *- coding: utf- 8 - *-
from aiogram import BaseMiddleware
from modules import i18n


class I18nMiddleware(BaseMiddleware):
    """Puts the sender's bot language into the context for the handler."""

    async def __call__(self, handler, event, data):
        user = getattr(event, 'from_user', None)
        lang = i18n.resolve_user(user) if user else i18n.DEFAULT_LANG
        token = i18n.set_current(lang)
        try:
            return await handler(event, data)
        finally:
            i18n.reset_current(token)

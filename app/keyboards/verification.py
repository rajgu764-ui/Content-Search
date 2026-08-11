"""Verification-related keyboard builders."""

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def verify_now_keyboard(url: str, callback: str = "noop") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔐 Verify Now", url=url)],
        [InlineKeyboardButton(text="🔙 Back", callback_data=callback)],
    ])


def verification_status_keyboard(verified: bool, callback: str = "nav:verify") -> InlineKeyboardMarkup:
    if verified:
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")],
        ])
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔐 Verify Now", callback_data="access:verify_start")],
        [InlineKeyboardButton(text="🏠 Home", callback_data="nav:home")],
    ])


def expired_verification_keyboard(callback_base_url: str, token: str,
                                  callback: str = "nav:verify") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔐 Verify Now", url=f"{callback_base_url.rstrip('/')}/verify/{token}")],
        [InlineKeyboardButton(text="🔙 Back", callback_data=callback)],
    ])

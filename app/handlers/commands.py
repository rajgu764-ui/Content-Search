"""
Commands router — additional command registration (aliases start router).

/start and other user commands live in handlers/start.py; this module exists
to keep the documented project structure (handlers/commands.py) and provide
any extra command wiring.
"""

from __future__ import annotations

from aiogram import Router

from app.handlers.start import router as start_router

router = Router(name="commands")
router.include_router(start_router)

from aiogram import Router

from app.telegram.handlers import (
    catalog,
    conversations,
    menu,
    onboarding,
    orders,
    settings_handlers,
    system,
)


def build_root_router() -> Router:
    root = Router(name="root")
    # onboarding first: its challenge-code catcher must see messages early
    root.include_router(onboarding.router)
    root.include_router(menu.router)
    root.include_router(catalog.router)
    root.include_router(settings_handlers.router)
    root.include_router(conversations.router)
    root.include_router(orders.router)
    root.include_router(system.router)
    return root

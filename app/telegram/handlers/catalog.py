"""Catalog management: list/add/edit/delete products, Excel import, template."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from app.db import db_session
from app.locales import t
from app.models import Product
from app.services.catalog.importer import build_template_bytes, import_xlsx
from app.services.catalog.service import all_products, upsert_product
from app.telegram.keyboards import back_kb, cancel_kb, catalog_menu_kb, product_kb
from app.telegram.states import AddProduct, EditProduct, ImportExcel
from app.utils.persian import digits_to_en, format_toman, normalize

router = Router(name="catalog")

_TRUTHY = {"بله", "اره", "آره", "yes", "y", "1", "true", "موجود"}


def _parse_price_text(text: str) -> int | None:
    cleaned = digits_to_en(text).replace(",", "").replace("\u066c", "").strip()
    if not cleaned.isdigit():
        return None
    return int(cleaned)


def _parse_aliases(text: str) -> list[str]:
    if text.strip() in ("-", ""):
        return []
    return [a.strip() for a in text.replace("،", ",").split(",") if a.strip()]


async def _show_catalog(target, edit: bool = False) -> None:
    products = await all_products()
    text = t("catalog_menu", count=len(products))
    kb = catalog_menu_kb(products)
    if edit:
        await target.edit_text(text, reply_markup=kb)
    else:
        await target.answer(text, reply_markup=kb)


def _product_card(p: Product) -> str:
    return t("product_card",
             name=p.name,
             price=format_toman(p.price),
             stock=t("in_stock_yes") if p.in_stock else t("in_stock_no"),
             aliases=", ".join(p.aliases or []) or "-",
             desc=p.description or "")


# ---------------------------------------------------------------- navigation
@router.callback_query(F.data == "menu:catalog")
async def cb_catalog(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await _show_catalog(callback.message, edit=True)
    await callback.answer()


@router.callback_query(F.data.startswith("cat:view:"))
async def cb_view(callback: CallbackQuery) -> None:
    product_id = int(callback.data.split(":")[2])
    async with db_session() as session:
        p = await session.get(Product, product_id)
    if p is None:
        await callback.answer(t("product_deleted"))
        return
    if p.photo_file_id:
        await callback.message.answer_photo(p.photo_file_id, caption=_product_card(p),
                                            reply_markup=product_kb(p))
        await callback.message.delete()
    else:
        await callback.message.edit_text(_product_card(p), reply_markup=product_kb(p))
    await callback.answer()


# ---------------------------------------------------------------- add product FSM
@router.callback_query(F.data == "cat:add")
async def cb_add(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddProduct.name)
    await callback.message.answer(t("add_name"), reply_markup=cancel_kb())
    await callback.answer()


@router.message(AddProduct.name, F.text)
async def add_name(message: Message, state: FSMContext) -> None:
    await state.update_data(name=message.text.strip())
    await state.set_state(AddProduct.aliases)
    await message.answer(t("add_aliases"), reply_markup=cancel_kb())


@router.message(AddProduct.aliases, F.text)
async def add_aliases(message: Message, state: FSMContext) -> None:
    await state.update_data(aliases=_parse_aliases(message.text))
    await state.set_state(AddProduct.price)
    await message.answer(t("add_price"), reply_markup=cancel_kb())


@router.message(AddProduct.price, F.text)
async def add_price(message: Message, state: FSMContext) -> None:
    price = _parse_price_text(message.text)
    if price is None:
        await message.answer(t("add_price_invalid"))
        return
    await state.update_data(price=price)
    await state.set_state(AddProduct.stock)
    await message.answer(t("add_stock"), reply_markup=cancel_kb())


@router.message(AddProduct.stock, F.text)
async def add_stock(message: Message, state: FSMContext) -> None:
    await state.update_data(in_stock=normalize(message.text) in _TRUTHY)
    await state.set_state(AddProduct.photo)
    await message.answer(t("add_photo"), reply_markup=cancel_kb())


@router.message(AddProduct.photo, F.photo)
async def add_photo(message: Message, state: FSMContext) -> None:
    await state.update_data(photo_file_id=message.photo[-1].file_id)
    await state.set_state(AddProduct.description)
    await message.answer(t("add_desc"), reply_markup=cancel_kb())


@router.message(AddProduct.photo, F.text)
async def add_photo_skip(message: Message, state: FSMContext) -> None:
    await state.update_data(photo_file_id=None)
    await state.set_state(AddProduct.description)
    await message.answer(t("add_desc"), reply_markup=cancel_kb())


@router.message(AddProduct.description, F.text)
async def add_description(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    description = None if message.text.strip() == "-" else message.text.strip()
    await upsert_product(
        data["name"],
        aliases=data.get("aliases") or [],
        price=data.get("price", 0),
        in_stock=data.get("in_stock", True),
        photo_file_id=data.get("photo_file_id"),
        description=description,
    )
    await message.answer(t("product_saved", name=data["name"]))
    await _show_catalog(message)


# ---------------------------------------------------------------- edit / delete
@router.callback_query(F.data.startswith("cat:price:"))
async def cb_edit_price(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(EditProduct.price)
    await state.update_data(product_id=int(callback.data.split(":")[2]))
    await callback.message.answer(t("edit_price_prompt"), reply_markup=cancel_kb())
    await callback.answer()


@router.message(EditProduct.price, F.text)
async def edit_price(message: Message, state: FSMContext) -> None:
    price = _parse_price_text(message.text)
    if price is None:
        await message.answer(t("add_price_invalid"))
        return
    data = await state.get_data()
    await state.clear()
    async with db_session() as session:
        p = await session.get(Product, data["product_id"])
        if p:
            p.price = price
    await message.answer(t("saved"))
    await _show_catalog(message)


@router.callback_query(F.data.startswith("cat:aliases:"))
async def cb_edit_aliases(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(EditProduct.aliases)
    await state.update_data(product_id=int(callback.data.split(":")[2]))
    await callback.message.answer(t("edit_aliases_prompt"), reply_markup=cancel_kb())
    await callback.answer()


@router.message(EditProduct.aliases, F.text)
async def edit_aliases(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    async with db_session() as session:
        p = await session.get(Product, data["product_id"])
        if p:
            p.aliases = _parse_aliases(message.text)
    await message.answer(t("saved"))
    await _show_catalog(message)


@router.callback_query(F.data.startswith("cat:stock:"))
async def cb_toggle_stock(callback: CallbackQuery) -> None:
    product_id = int(callback.data.split(":")[2])
    async with db_session() as session:
        p = await session.get(Product, product_id)
        if p:
            p.in_stock = not p.in_stock
    await callback.answer(t("saved"))
    async with db_session() as session:
        p = await session.get(Product, product_id)
    if p:
        try:
            await callback.message.edit_text(_product_card(p), reply_markup=product_kb(p))
        except Exception:  # photo message can't be edited as text
            await callback.message.answer(_product_card(p), reply_markup=product_kb(p))


@router.callback_query(F.data.startswith("cat:del:"))
async def cb_delete(callback: CallbackQuery) -> None:
    product_id = int(callback.data.split(":")[2])
    async with db_session() as session:
        p = await session.get(Product, product_id)
        if p:
            await session.delete(p)
    await callback.answer(t("product_deleted"))
    await _show_catalog(callback.message)


# ---------------------------------------------------------------- excel import / template
@router.callback_query(F.data == "cat:template")
async def cb_template(callback: CallbackQuery) -> None:
    content = build_template_bytes()
    await callback.message.answer_document(
        BufferedInputFile(content, filename="catalog_template.xlsx"))
    await callback.answer()


@router.callback_query(F.data == "cat:import")
async def cb_import(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ImportExcel.file)
    await callback.message.answer(t("import_prompt"), reply_markup=cancel_kb())
    await callback.answer()


@router.message(ImportExcel.file, F.document)
async def import_file(message: Message, state: FSMContext) -> None:
    await state.clear()
    try:
        file = await message.bot.get_file(message.document.file_id)
        buffer = await message.bot.download_file(file.file_path)
        report = await import_xlsx(buffer.read())
        text = t("import_done", created=report.created, updated=report.updated,
                 errors=len(report.errors))
        if report.errors:
            text += "\n" + "\n".join(report.errors[:10])
        await message.answer(text)
    except Exception as exc:  # noqa: BLE001
        await message.answer(t("import_failed", error=str(exc)[:200]))
    await _show_catalog(message)

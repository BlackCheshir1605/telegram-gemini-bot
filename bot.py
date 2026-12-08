import asyncio
import os
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from dotenv import load_dotenv
from google import genai

load_dotenv()

bot = Bot(token=os.environ["BOT_TOKEN"])
dp = Dispatcher()
ai_client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

user_modes: dict[int, str] = {}
user_notes: dict[int, list[str]] = {}


def menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="ШІ-чат", callback_data="mode:chat"),
                InlineKeyboardButton(text="Перекладач", callback_data="mode:translate"),
            ],
            [
                InlineKeyboardButton(text="Коротко", callback_data="mode:summary"),
                InlineKeyboardButton(text="Нотатки", callback_data="notes:list"),
            ],
        ]
    )


def get_prompt(mode: str) -> str:
    prompts = {
        "chat": "Відповідай просто, зрозуміло та українською мовою.",
        "translate": "Якщо текст українською — переклади англійською. Якщо іншою мовою — переклади українською.",
        "summary": "Випиши головні думки з тексту коротким списком.",
    }
    return prompts.get(mode, prompts["chat"])


@dp.message(CommandStart())
async def start_cmd(message: Message) -> None:
    user_modes.setdefault(message.from_user.id, "chat")
    await message.answer(
        "Привіт! Напиши мені, надішли фото або обери кнопку.\n"
        "Команди: /note текст — зберегти нотатку, /notes — показати нотатки.",
        reply_markup=menu_kb(),
    )


@dp.message(Command("note"))
async def add_note(message: Message) -> None:
    uid = message.from_user.id
    text = (message.text or "").replace("/note", "", 1).strip()
    if not text:
        await message.answer("Напиши так: /note зробити домашку")
        return
    user_notes.setdefault(uid, []).append(text)
    await message.answer("Збережено в нотатки.")


@dp.message(Command("notes"))
async def list_notes(message: Message) -> None:
    notes = user_notes.get(message.from_user.id, [])
    if not notes:
        await message.answer("Нотаток поки немає.")
        return
    lines = "\n".join(f"{i + 1}. {item}" for i, item in enumerate(notes))
    await message.answer(f"Твої нотатки:\n{lines}")


@dp.callback_query(F.data.startswith("mode:"))
async def change_mode(callback) -> None:
    mode = callback.data.split(":", 1)[1]
    user_modes[callback.from_user.id] = mode
    await callback.message.answer(f"Режим змінено: {mode}")
    await callback.answer()


@dp.callback_query(F.data == "notes:list")
async def show_notes_btn(callback) -> None:
    await list_notes(callback.message)
    await callback.answer()


@dp.message(F.photo)
async def photo_handler(message: Message) -> None:
    await bot.send_chat_action(message.chat.id, "typing")
    photo = message.photo[-1]
    file_info = await bot.get_file(photo.file_id)
    file_bytes = await bot.download_file(file_info.file_path)

    prompt = message.caption or "Що зображено на фото? Поясни просто."
    res = await asyncio.to_thread(
        ai_client.models.generate_content,
        model="gemini-3.6-flash",
        contents=[
            genai.types.Part.from_bytes(data=file_bytes.read(), mime_type="image/jpeg"),
            prompt,
        ],
    )
    await message.answer(res.text or "Не вийшло розпізнати фото.")


@dp.message(F.text)
async def text_handler(message: Message) -> None:
    mode = user_modes.get(message.from_user.id, "chat")
    await bot.send_chat_action(message.chat.id, "typing")
    res = await asyncio.to_thread(
        ai_client.models.generate_content,
        model="gemini-3.6-flash",
        contents=message.text,
        config=genai.types.GenerateContentConfig(system_instruction=get_prompt(mode)),
    )
    await message.answer(res.text or "Порожня відповідь.")


async def main() -> None:
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
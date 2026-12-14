"""Nouramooz Bale bot. Bale's bot API mirrors Telegram's (getUpdates, sendMessage, inline keyboards).

Verify endpoint names and rate limits against Bale's docs before launch.
Commands: /start CODE (link account), /review, /quick, /stop and /resume (reminders).
Reminders come from the API's outbox; what was sent is reported back so nothing repeats.
Files are not accepted: only admins add papers; others send a request on the website.
"""
import asyncio
import os

import httpx

API = os.environ.get("API_URL", "http://localhost:8000")
TOKEN = os.environ.get("BALE_BOT_TOKEN", "")
BASE = f"{os.environ.get('BALE_API_BASE', 'https://tapi.bale.ai')}/bot{TOKEN}"
DEV = os.environ.get("DEV_MODE", "").lower() in ("1", "true", "yes")
SECRET = os.environ.get("BOT_SECRET") or ("dev-bot-secret" if DEV else "")
WEB = os.environ.get("WEB_BASE_URL", "http://localhost:3000")
OUTBOX_SECONDS = int(os.environ.get("OUTBOX_SECONDS", "300"))
HELP = "/review مرور امروز\n/quick آزمون سریع ۵ سؤالی\n/stop خاموش کردن یادآوری‌ها\n/resume روشن کردن دوباره"

sessions: dict[str, dict] = {}  # chat_id -> quick exam state


def encode_cb(kind: str, ref: int, idx: int) -> str:
    return f"{kind}:{ref}:{idx}"


def decode_cb(data: str) -> tuple[str, int, int]:
    kind, ref, idx = data.split(":")
    return kind, int(ref), int(idx)


def options_keyboard(kind: str, ref: int, options: list[str]) -> dict:
    return {"inline_keyboard": [[{"text": o[:60], "callback_data": encode_cb(kind, ref, i)}]
                                for i, o in enumerate(options)]}


class Bot:
    def __init__(self, http: httpx.AsyncClient):
        self.http = http

    async def tg(self, method: str, **params):
        r = await self.http.post(f"{BASE}/{method}", json=params)
        return r.json()

    async def say(self, chat_id, text: str, keyboard: dict | None = None):
        params = {"chat_id": chat_id, "text": text}
        if keyboard:
            params["reply_markup"] = keyboard
        await self.tg("sendMessage", **params)

    async def user_headers(self, chat_id) -> dict | None:
        r = await self.http.post(f"{API}/auth/bot/token", params={"chat_id": str(chat_id)},
                                 headers={"X-Bot-Secret": SECRET})
        if r.status_code != 200:
            return None
        return {"Authorization": f"Bearer {r.json()['token']}"}

    # ---------- handlers ----------
    async def on_message(self, msg: dict):
        chat_id = msg["chat"]["id"]
        text = (msg.get("text") or "").strip()
        if text.startswith("/start"):
            parts = text.split()
            if len(parts) == 2:
                r = await self.http.post(f"{API}/auth/bot/link", headers={"X-Bot-Secret": SECRET},
                                         params={"chat_id": str(chat_id), "code": parts[1]})
                await self.say(chat_id, f"حساب شما وصل شد ✅\n{HELP}"
                               if r.status_code == 200 else "کد نامعتبر است. از وب‌سایت کد جدید بگیرید.")
            else:
                await self.say(chat_id, f"سلام! برای اتصال حساب، در وب‌سایت ({WEB}) کد اتصال بگیرید و بفرستید:\n/start کد")
            return
        headers = await self.user_headers(chat_id)
        if not headers:
            await self.say(chat_id, f"ابتدا حساب خود را وصل کنید: در {WEB} کد اتصال بگیرید و /start کد را بفرستید.")
            return
        if text == "/review":
            await self.next_review(chat_id, headers)
        elif text == "/quick":
            await self.start_quick(chat_id, headers)
        elif text in ("/stop", "/resume"):
            on = text == "/resume"
            await self.http.post(f"{API}/bot/reminders", headers={"X-Bot-Secret": SECRET},
                                 params={"chat_id": str(chat_id), "on": str(on).lower()})
            await self.say(chat_id, "یادآوری‌ها روشن شد." if on else "یادآوری‌ها خاموش شد. برای روشن کردن /resume را بفرست.")
        elif msg.get("photo") or msg.get("document"):
            await self.say(chat_id, f"فایل در ربات پذیرفته نمی‌شود. برای افزودن نمونه سوال، در {WEB}/tickets درخواست ثبت کنید.")
        else:
            await self.say(chat_id, HELP)

    async def next_review(self, chat_id, headers):
        r = (await self.http.get(f"{API}/review/queue", params={"limit": 1}, headers=headers)).json()
        if not r["cards"]:
            await self.say(chat_id, "امروز کارتی برای مرور نیست. 🎉")
            return
        c = r["cards"][0]
        await self.say(chat_id, c["text"], options_keyboard("rv", c["card_id"], c["options"]))

    async def start_quick(self, chat_id, headers):
        courses = (await self.http.get(f"{API}/courses", headers=headers)).json()
        enrolled = [c for c in courses if c["enrolled"]] or courses
        if not enrolled:
            await self.say(chat_id, "هنوز درسی وجود ندارد.")
            return
        r = await self.http.post(f"{API}/exams", headers=headers,
                                 json={"course_id": enrolled[0]["id"], "kind": "quick"})
        if r.status_code != 200:
            await self.say(chat_id, r.json().get("detail", "آزمون ساخته نشد"))
            return
        e = r.json()
        sessions[str(chat_id)] = {"attempt": e["attempt_id"], "questions": e["questions"], "i": 0}
        await self.ask_quick(chat_id)

    async def ask_quick(self, chat_id):
        s = sessions[str(chat_id)]
        q = s["questions"][s["i"]]
        await self.say(chat_id, f"سؤال {s['i'] + 1} از {len(s['questions'])}\n{q['text']}",
                       options_keyboard("qz", q["id"], q["options"]))

    async def on_callback(self, cb: dict):
        chat_id = cb["message"]["chat"]["id"]
        kind, ref, idx = decode_cb(cb["data"])
        await self.tg("answerCallbackQuery", callback_query_id=cb["id"])
        headers = await self.user_headers(chat_id)
        if not headers:
            return
        if kind == "rv":
            r = (await self.http.post(f"{API}/review/{ref}/answer", headers=headers,
                                      json={"chosen_index": idx})).json()
            note = "درست ✅" if r["is_correct"] else "نادرست ❌"
            if r.get("explanation"):
                note += f"\n{r['explanation']}"
            await self.say(chat_id, note)
            await self.next_review(chat_id, headers)
        elif kind == "qz" and str(chat_id) in sessions:
            s = sessions[str(chat_id)]
            r = (await self.http.post(f"{API}/exams/{s['attempt']}/answer", headers=headers,
                                      json={"question_id": ref, "chosen_index": idx})).json()
            await self.say(chat_id, "درست ✅" if r.get("is_correct") else "نادرست ❌")
            s["i"] += 1
            if s["i"] < len(s["questions"]):
                await self.ask_quick(chat_id)
            else:
                res = (await self.http.post(f"{API}/exams/{s['attempt']}/finish", headers=headers)).json()
                sessions.pop(str(chat_id), None)
                await self.say(chat_id, f"نتیجه: {res['correct']} از {res['total']} ({res['score']}٪)\n"
                                        f"جزئیات و مرور: {WEB}")

    # ---------- loops ----------
    async def poll(self):
        offset = 0
        while True:
            res = await self.tg("getUpdates", offset=offset, timeout=25)
            for u in res.get("result", []):
                offset = u["update_id"] + 1
                try:
                    if "message" in u:
                        await self.on_message(u["message"])
                    elif "callback_query" in u:
                        await self.on_callback(u["callback_query"])
                except Exception as e:  # one bad update must not stop the bot
                    print("update failed:", e)

    async def send_outbox(self) -> int:
        """Send what is due. Only messages Bale accepted are marked sent; the rest are retried."""
        headers = {"X-Bot-Secret": SECRET}
        r = await self.http.get(f"{API}/bot/outbox", headers=headers)
        delivered = []
        for item in r.json() if r.status_code == 200 else []:
            res = await self.tg("sendMessage", chat_id=item["chat_id"], text=item["text"])
            if res.get("ok"):
                delivered.append({"chat_id": item["chat_id"], "key": item["key"]})
            await asyncio.sleep(0.1)  # stay well under the send rate limit
        if delivered:
            await self.http.post(f"{API}/bot/outbox/sent", headers=headers, json=delivered)
        return len(delivered)

    async def reminders(self):
        while True:
            try:
                await self.send_outbox()
            except Exception as e:  # the API or Bale being down must not end the loop
                print("reminders failed:", e)
            await asyncio.sleep(OUTBOX_SECONDS)


async def main():
    if not TOKEN:
        raise SystemExit("BALE_BOT_TOKEN is not set")
    if not DEV and (len(SECRET) < 32 or SECRET == "dev-bot-secret"):
        raise SystemExit("BOT_SECRET must be a long random value (openssl rand -hex 32). "
                         "On your own computer only, set DEV_MODE=true.")
    async with httpx.AsyncClient(timeout=40) as http:
        bot = Bot(http)
        await asyncio.gather(bot.poll(), bot.reminders())


if __name__ == "__main__":
    asyncio.run(main())

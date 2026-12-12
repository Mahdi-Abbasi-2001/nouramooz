import asyncio

import bot


class FakeResp:
    def __init__(self, status=200, data=None):
        self.status_code, self._d = status, data

    def json(self):
        return self._d


class FakeHTTP:
    """Records the bot's calls so handlers can be tested without Bale or the API."""
    def __init__(self, review_cards):
        self.cards, self.sent = review_cards, []

    async def post(self, url, **kw):
        if url.endswith("/auth/bot/token"):
            return FakeResp(200, {"token": "t"})
        if url.endswith("/answerCallbackQuery") or url.endswith("/sendMessage"):
            self.sent.append(kw["json"])
            return FakeResp(200, {"ok": True})
        if "/review/" in url:
            return FakeResp(200, {"is_correct": False, "explanation": "چون…"})
        raise AssertionError(url)

    async def get(self, url, **kw):
        return FakeResp(200, {"cards": self.cards})


def test_callback_roundtrip():
    assert bot.decode_cb(bot.encode_cb("rv", 12, 3)) == ("rv", 12, 3)


def test_review_flow_sends_question_then_feedback():
    http = FakeHTTP([{"card_id": 5, "text": "سؤال؟", "options": ["a", "b", "c", "d"]}])
    b = bot.Bot(http)
    asyncio.run(b.on_callback({"id": "1", "data": "rv:5:2", "message": {"chat": {"id": 9}}}))
    texts = [m.get("text", "") for m in http.sent]
    assert any("نادرست" in t for t in texts) and any("سؤال؟" in t for t in texts)


class OutboxHTTP(FakeHTTP):
    def __init__(self):
        super().__init__([])
        self.marked = None

    async def get(self, url, **kw):
        return FakeResp(200, [{"chat_id": "1", "key": "a", "text": "x"}, {"chat_id": "2", "key": "b", "text": "y"}])

    async def post(self, url, **kw):
        if url.endswith("/sendMessage"):
            return FakeResp(200, {"ok": kw["json"]["chat_id"] == "1"})
        self.marked = kw["json"]
        return FakeResp(200, {"ok": True})


def test_only_delivered_messages_are_marked_sent():
    http = OutboxHTTP()
    assert asyncio.run(bot.Bot(http).send_outbox()) == 1
    assert http.marked == [{"chat_id": "1", "key": "a"}]

"""Check what the configured provider can do. Never prints the key.

Run from api/:  .venv/bin/python -m scripts.check_llm
"""
from app.config import get_settings
from app.llm.client import OpenAICompatLLM, extract_json


def check(name, fn):
    try:
        print(f"OK    {name}: {fn()}")
    except Exception as e:
        print(f"FAIL  {name}: {type(e).__name__}: {str(e)[:200]}")


def main() -> None:
    s = get_settings()
    if not s.llm_api_key:
        raise SystemExit("LLM_API_KEY is empty. Put it in api/.env")
    llm = OpenAICompatLLM()
    c = llm.client
    print(f"base URL {s.llm_base_url}, chat model {s.llm_model or '(none)'}")
    check("list models", lambda: ", ".join(m.id for m in c.models.list().data))
    check("Persian JSON reply", lambda: llm.chat_json(
        'Reply only with JSON {"answer": string}.', "پایتخت ایران کدام شهر است؟"))

    def tools():
        r = c.chat.completions.create(model=s.llm_model, messages=[
            {"role": "user", "content": "Use the tool to get the weak topics of course 3."}], tools=[{
                "type": "function", "function": {"name": "get_weak_topics", "parameters": {
                    "type": "object", "properties": {"course_id": {"type": "integer"}},
                    "required": ["course_id"]}}}])
        calls = r.choices[0].message.tool_calls
        if not calls:
            raise ValueError("the model answered without calling the tool")
        return f"{calls[0].function.name} {extract_json(calls[0].function.arguments)}"

    check("tool calling (needed for the coach agent)", tools)
    if s.llm_vision_model:
        import io

        from PIL import Image, ImageDraw

        img = Image.new("RGB", (300, 80), "white")
        ImageDraw.Draw(img).text((20, 30), "EXAM 14031", fill="black")
        buf = io.BytesIO()
        img.save(buf, "PNG")
        check("image reading", lambda: llm.vision_text(buf.getvalue(), "Transcribe the text."))
    else:
        print("SKIP  image reading: LLM_VISION_MODEL is empty (using Tesseract)")


if __name__ == "__main__":
    main()

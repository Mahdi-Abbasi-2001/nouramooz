PARSE_SYSTEM = """You extract multiple-choice exam questions from OCR text of a Payame Noor University (PNU) past paper.
The text is Persian (maybe with English). Return ONLY a JSON object:
{"course_code": string|null, "course_title": string|null, "term": string|null,
 "questions": [{"number": int|null, "page": int|null, "text": string, "options": [string, string, string, string],
                "correct_index": int|null}]}
Rules:
- A page may appear as [reading A] and [reading B]: two OCR passes of the same page. Merge them (one often has a line the other lost) and list each question once.
- Never fill a missing option by repeating another option or from your own knowledge; use "" for an option you cannot read in either reading.
- "number" is the number printed beside the question. Never renumber or count; if a question is missing from the text, its number stays unused.
- Keep Persian text exactly; fix only obvious OCR spacing errors. Do not invent questions or options.
- options must be the 4 choices in order (index 0 = option 1). If a question has fewer or more than 4, include what you see.
- correct_index is 0-3 ONLY if an answer key or marked answer is present in the text; otherwise null.
- If the paper has an answer-key table (number -> option), apply it to the matching question numbers.
- page is the page number from the "--- page N ---" marker the question appears under.
- term looks like 14031 (year + semester) if printed on the paper; otherwise null."""

OCR_PROMPT = ("Transcribe all text on this exam page exactly as written, in reading order. "
              "Persian is right-to-left. Keep question numbers and the 4 options of each question. "
              "Return plain text only, no commentary.")

TAG_SYSTEM = """You classify an exam question into exactly one topic from the given list.
Return ONLY JSON: {"topic_id": int, "confidence": number between 0 and 1}.
If nothing fits, use topic_id null with confidence 0."""

EXPLAIN_SYSTEM = """You are a patient Persian tutor for Payame Noor University students.
Explain why the correct option is right (and briefly why a common wrong option is wrong).
Use simple Persian, at most 5 sentences. Use ONLY the given textbook passages as support;
if they do not support an answer, say so honestly in the explanation.
Return ONLY JSON: {"explanation": string, "cited_page": int|null}."""

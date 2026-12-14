# Study coach (phases 1 and 2 built)

## What it does
Each day the coach decides what one student should do for each course, prepares it, explains why, and adjusts
after seeing the result. That loop (observe, decide, act, check) is what makes it an agent; today the app only has
fixed AI steps in the ingestion pipeline.

Example, shown on the course dashboard and sent in Bale:
> امروز ۱۵ دقیقه: ۶ کارت مرور، سپس ۵ سؤال از «حروف اضافه». چرا؟ این مبحث در هر ۴ ترم آمده و دقت تو در آن ۴۵٪ است.

## Phase 1: rule-based plan (no LLM) — BUILT
Code: `api/app/coach.py`, `api/app/routers/coach.py`, `web/components/coach.tsx`. Includes the dashboard card,
skip/done, and the minutes-per-day setting from Phase 3; Bale delivery is not built.
- Priority per topic = share of terms it appeared in × (1 − student's accuracy; 0.5 if never answered).
- Daily plan = due FSRS cards first, then questions from the top topics, within the student's minutes per day;
  in the last 3 days before the exam, only the most frequent topics and missed questions.
- This is the fallback whenever the model is unavailable, and the baseline the agent has to beat.

## Phase 2: the agent loop — BUILT
Code: `api/app/agent.py`, tests in `api/tests/test_agent.py`. Differences from the design below: the model has no
`create_practice_set`; it names topics and amounts in `save_plan` and the server picks the questions and writes
every number in the reasons. It is opt-in, runs in a background thread, and keeps the rule plan on any failure.
`GET /admin/coach-runs` shows each run and compares how often agent and rule items get done.

The model gets the student's state and a small set of tools, all scoped to that one student:

| Tool | Reads or writes | Backed by |
|---|---|---|
| get_progress(course) | read | `/review/progress`, `services.readiness` |
| get_topic_map(course) | read | `services.topic_map` |
| get_missed_questions(course) | read | answers and review cards |
| get_recent_plans(course) | read | new `study_plan` table: what was suggested and what got done |
| create_practice_set(course, topics, n) | write | `services.build_exam` |
| save_plan(items, reason_fa) | write | new `study_plan` table |

Guardrails:
- **Never discusses sources (required).** The coach does not answer questions about where questions come from,
  which files or websites it has access to, or what it has parsed before. It gives one fixed reply in Persian
  («درباره منبع سؤال‌ها و فایل‌ها نمی‌توانم توضیح بدهم.») and returns to studying. This is enforced by design, not only
  by instruction: no tool returns papers, file names, paths, sources, page images or upload history, and none of
  that is ever put in the model's context. Test this with adversarial prompts before release.
- At most 6 tool calls and a fixed token budget per run; one run per student per day.
- It only picks from approved questions; it never writes questions or answers.
- Output is validated against a schema; anything invalid falls back to the Phase 1 plan.
- No phone number or name is sent to the model.
- Each run is logged (tools called, plan, reason) so an admin can inspect any decision.
- The student sees the reason and can skip or change the plan.

## Phase 3: delivery and follow-up
- "برنامه امروز" card on the course dashboard: 2 or 3 items, a "چرا؟" line, done / skip.
- Morning Bale message replacing today's generic reminder, with a button to start.
- A "minutes per day" setting, asked once. The coach is opt-in.
- API: `GET /coach/today?course_id=`, `POST /coach/today/{item}/done`, `PUT /coach/settings`.

## Phase 4: does it help?
Log plan completion, return rate, and accuracy on topics before and after. Split pilot students between the rule
plan and the agent plan. With a small pilot the result is only indicative; report it that way.

## Needed before Phase 2
- A model endpoint reachable from Iran that supports tool calling (check this first).
- Real courses with tagged questions from several terms; with demo data the coach has nothing to reason about.

## Cost control
One short run per active student per day, only for students who opened the app or bot in the last week.

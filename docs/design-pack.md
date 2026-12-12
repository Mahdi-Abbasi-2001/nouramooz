# Nouramooz design pack (for the UI/UX stage)

Product: a Persian study companion for Payame Noor University students. Name means "learning with light".
Audience: mostly adults studying alone, many on phones, often on slow or unstable connections. Tone: calm, friendly, direct.
Language: Persian only, **right-to-left**, Persian digits in the UI. Suggested font: Vazirmatn.
Mixed content: exam questions may contain English or code fragments inside Persian text. Treat those as left-to-right
islands (the minimal UI currently mangles `She ___ here since 2020.`; see `screens/exam-result.jpg`).
Design for **mobile first**; desktop is secondary. The API contract is in `openapi.json`.

## Screens

### Student app
| Screen | Purpose | Data shown | Actions |
|---|---|---|---|
| Login | Sign in with mobile number | phone field, 5-digit code field | request code, verify |
| Home / my courses | Pick a course | course title, question count, enrolled mark, days to exam | open course, log out |
| Course dashboard | Hub for one course | readiness today and on exam day, days left, due review cards, weak topics, topic map, repetition rate | start mock exam, quick exam (5), repeated-questions practice, set exam date, open question bank |
| Topic map | Show which topics come up most | per topic: question count, share of terms it appeared in; overall repetition rate | tap a topic to practice it |
| Question bank | Browse approved questions | text, term, "appeared in N terms" badge; filters by topic, term, repeated only | filter, open question, report a mistake |
| Exam | Take mock / quick / practice | question, 4 options, timer, progress; practice shows instant feedback and explanation | pick option, finish |
| Exam result | See score and learn | score, correct/total, per-topic score, each question with correct answer, explanation and textbook page | go to review, retry weak topics |
| Daily review | Spaced repetition | one card at a time: question, options; after answering: correct/incorrect, explanation, next due | answer, next |
| Bale link | Connect the Bale bot | 6-character code | copy code |
| Submit a paper | Crowdsource past papers | file picker (PDF/photo), course, term | upload (goes to admin approval) |

### Admin
| Screen | Purpose | Data | Actions |
|---|---|---|---|
| Stats | Evidence for the festival report | users, active in 7 days, returning, exams finished, answers, per-course questions / terms / repetition rate, open reports | none |
| Courses and topics | Set up | course, topics (textbook chapters) | add course, add topic, add alias |
| Papers | Upload and track processing | status (submitted, processing, parsed, failed + error) | upload, reprocess |
| Question review | The most important admin screen | side by side: original page image and parsed question (text, 4 options, correct option, topic); lowest confidence first | edit, approve, reject, save |
| Explanations | Review drafts | question, draft explanation, citation | approve, flag, edit |
| Reports | Student-reported mistakes | question, reason | resolve |

### Bale bot messages (text, not visual)
Link account, review card with inline option buttons, correct/incorrect feedback with explanation, quick exam
(5 questions, result summary with link), paper upload thank-you, daily reminder ("N cards due, D days to exam").

## Main flows
1. **Study session:** login, pick course, set exam date, take a mock exam, see result, review mistakes the next days.
2. **Daily habit:** reminder in Bale, answer review cards (2 to 5 minutes), see readiness go up.
3. **Admin ingestion:** upload paper, wait for parsing, review lowest-confidence questions, approve, rebuild repeat groups.
4. **Contribute:** student uploads a paper photo, admin reviews, bank grows.

## States to design
Empty course (no approved questions yet), loading, upload processing, exam time running out (last minute),
exam finished with no answers, no cards due today ("all done"), offline or slow network, session expired.

## Ideas worth designing well
- The topic map as a visual heatmap (the main wow moment for judges and students).
- Readiness meter with the exam-day forecast.
- "Appeared in N terms" badge on questions.
- A "night before the exam" mode that lists only the highest-frequency topics (not built yet).

## Files
`openapi.json` full API contract (39 endpoints) · `screens/*.jpg` screenshots of the current minimal UI.

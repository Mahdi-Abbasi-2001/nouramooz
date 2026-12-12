"use client";
import { use, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

export default function ExamPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [exam, setExam] = useState<any>(null);
  const [chosen, setChosen] = useState<Record<number, number>>({});
  const [feedback, setFeedback] = useState<Record<number, any>>({});
  const [result, setResult] = useState<any>(null);
  const [left, setLeft] = useState(0);
  const finishing = useRef(false);

  useEffect(() => {
    const raw = sessionStorage.getItem(`exam-${id}`);
    if (raw) { const e = JSON.parse(raw); setExam(e); setLeft(e.minutes * 60); }
  }, [id]);
  useEffect(() => {
    if (!exam || result) return;
    const t = setInterval(() => setLeft(l => l - 1), 1000);
    return () => clearInterval(t);
  }, [exam, result]);
  useEffect(() => { if (exam && left <= 0 && !result && !finishing.current) finish(); });

  async function pick(qid: number, idx: number) {
    setChosen(c => ({ ...c, [qid]: idx }));
    const r = await api(`/exams/${id}/answer`, { body: { question_id: qid, chosen_index: idx } });
    if (exam.kind !== "mock") setFeedback(f => ({ ...f, [qid]: r }));
  }
  async function finish() {
    finishing.current = true;
    setResult(await api(`/exams/${id}/finish`, { method: "POST" }));
  }
  const mmss = (s: number) => `${Math.floor(Math.max(s, 0) / 60)}:${String(Math.max(s, 0) % 60).padStart(2, "0")}`;

  if (!exam) return <main><p>این آزمون پیدا نشد. از صفحه درس دوباره شروع کنید.</p></main>;
  if (result) return (
    <main>
      <h1>نتیجه: {result.score}٪ ({result.correct} از {result.total})</h1>
      <h2>به تفکیک مبحث</h2>
      <ul>{result.per_topic.map((t: any, i: number) => <li key={i}>{t.topic}: {t.correct} از {t.total}</li>)}</ul>
      <h2>مرور پاسخ‌ها</h2>
      <ol>{result.items.map((it: any) => (
        <li key={it.question_id}>
          <p>{it.text} — {it.is_correct ? "درست" : "نادرست"}</p>
          <p>پاسخ درست: {it.options[it.correct_index]}</p>
          {it.explanation && <p>توضیح: {it.explanation} {it.citation && <small>({it.citation})</small>}</p>}
        </li>))}</ol>
      <p>پاسخ‌های اشتباه به کارت مرور اضافه شدند. <a href="/review">مرور امروز</a></p>
    </main>
  );
  return (
    <main>
      <h1>{exam.kind === "mock" ? "آزمون شبیه‌سازی" : "تمرین"} — زمان باقی‌مانده {mmss(left)}</h1>
      <ol>{exam.questions.map((q: any) => (
        <li key={q.id}>
          <p>{q.text}</p>
          {q.options.map((o: string, i: number) => (
            <div key={i}><label><input type="radio" name={`q${q.id}`} checked={chosen[q.id] === i}
              onChange={() => pick(q.id, i)} /> {o}</label></div>))}
          {feedback[q.id] && <p>{feedback[q.id].is_correct ? "درست ✓" : `نادرست ✗ — پاسخ درست: ${q.options[feedback[q.id].correct_index]}`}
            {feedback[q.id].explanation && ` — ${feedback[q.id].explanation}`}</p>}
        </li>))}</ol>
      <button onClick={finish}>پایان آزمون</button>
    </main>
  );
}

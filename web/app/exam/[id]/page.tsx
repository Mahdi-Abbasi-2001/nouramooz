"use client";
import { use, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { Explanation, Loading, Meter, Option, Ring, StateBlock } from "@/components/ui";
import { clock, fa } from "@/lib/format";

export default function ExamPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [exam, setExam] = useState<any>(undefined);
  const [i, setI] = useState(0);
  const [feedback, setFeedback] = useState<Record<number, any>>({});
  const [result, setResult] = useState<any>(null);
  const [left, setLeft] = useState(0);
  const [error, setError] = useState("");
  const finishing = useRef(false);
  const key = `exam-${id}`;

  useEffect(() => {
    const raw = sessionStorage.getItem(key);
    const e = raw ? JSON.parse(raw) : null;
    setExam(e);
    if (e) setLeft(Math.round((e.deadline - Date.now()) / 1000));
  }, [key]);
  useEffect(() => {
    if (!exam || result) return;
    const t = setInterval(() => setLeft(Math.round((exam.deadline - Date.now()) / 1000)), 1000);
    return () => clearInterval(t);
  }, [exam, result]);
  useEffect(() => { if (exam && left <= 0 && !result && !finishing.current) finish(); });

  async function pick(qid: number, idx: number) {
    const next = { ...exam, chosen: { ...exam.chosen, [qid]: idx } };
    setExam(next); sessionStorage.setItem(key, JSON.stringify(next)); setError("");
    try {
      const r = await api(`/exams/${id}/answer`, { body: { question_id: qid, chosen_index: idx } });
      if (exam.kind !== "mock" && exam.kind !== "assignment") setFeedback(f => ({ ...f, [qid]: r }));
    } catch (e: any) { setError("پاسخ ذخیره نشد. دوباره انتخاب کن."); }
  }
  async function finish() {
    finishing.current = true; setError("");
    try { setResult(await api(`/exams/${id}/finish`, { method: "POST" })); }
    catch (e: any) { setError("آزمون ثبت نشد. اتصال را بررسی کن و دوباره «پایان» را بزن."); }
  }

  if (exam === undefined) return <main className="narrow"><Loading /></main>;
  if (!exam) return <main className="narrow"><StateBlock icon="?" title="این آزمون پیدا نشد"><a className="btn" href="/dashboard">از صفحه درس دوباره شروع کن</a></StateBlock></main>;

  if (result) {
    if (result.items.every((it: any) => it.chosen_index == null)) return (
      <main className="narrow"><StateBlock icon="…" title="پاسخی ثبت نشد">
        <p className="muted">این آزمون نمره‌ای ندارد. هر وقت آماده بودی دوباره شروع کن.</p><a className="btn" href="/dashboard">بازگشت به درس‌ها</a>
      </StateBlock></main>
    );
    return (
      <main className="narrow">
        <div className="stack">
          <div className="card" style={{ alignItems: "center" }}><Ring value={result.score / 100} /><h2>{fa(result.correct)} از {fa(result.total)} درست</h2></div>
          <div className="card"><b>به تفکیک مبحث</b>
            {result.per_topic.map((t: any) => <div key={t.topic}><div className="row">{t.topic_id ? <a href={`/topics/${t.topic_id}`}>{t.topic}</a> : <span>{t.topic}</span>}<span className="muted">{fa(t.correct)} از {fa(t.total)}</span></div><Meter value={t.correct / t.total} /></div>)}
          </div>
          {result.items.map((it: any, n: number) => (
            <div className="card" key={it.question_id}>
              <div className="row"><span className="muted">سؤال {fa(n + 1)}</span><span className={`pill ${it.is_correct ? "ok" : "no"}`}>{it.is_correct ? "درست" : it.chosen_index == null ? "بدون پاسخ" : "نادرست"}</span></div>
              <div className="q"><bdi>{it.text}</bdi></div>
              {!it.is_correct && it.chosen_index != null && <Option index={it.chosen_index} text={it.options[it.chosen_index]} state="bad" disabled />}
              <Option index={it.correct_index} text={it.options[it.correct_index]} state="good" disabled />
              <Explanation text={it.explanation} citation={it.citation} />
              {!it.is_correct && <a href={`/tutor?question=${it.question_id}`}>از استاد هوشمند بپرس ←</a>}
            </div>))}
          <p className="muted">پاسخ‌های اشتباه به کارت مرور اضافه شدند.</p>
          <a className="btn" href="/review">مرور امروز</a><a className="btn ghost" href="/dashboard">درس‌ها</a>
        </div>
      </main>
    );
  }

  const q = exam.questions[i];
  const chosen = exam.chosen[q.id];
  const fb = feedback[q.id];
  const total = exam.questions.length;
  return (
    <main className="narrow">
      <div className="stack">
        <div className="row">
          <span className={`pill ${left <= 60 ? "no" : ""}`} role="timer">{clock(left)}</span>
          <span className="muted">سؤال {fa(i + 1)} از {fa(total)}</span>
        </div>
        <Meter value={(i + 1) / total} />
        {left <= 60 && <div className="card alert" role="alert">کمتر از یک دقیقه مانده.</div>}
        <div className="card"><div className="q"><bdi>{q.text}</bdi></div>{q.repeat_count > 1 && <span className="pill" style={{ alignSelf: "flex-start" }}>در {fa(q.repeat_count)} ترم آمده</span>}</div>
        {q.options.map((o: string, k: number) => (
          <Option key={k} index={k} text={o} onClick={() => pick(q.id, k)} disabled={!!fb}
            state={fb ? (k === fb.correct_index ? "good" : k === chosen ? "bad" : undefined) : chosen === k ? "sel" : undefined} />))}
        {fb && <Explanation text={fb.explanation} citation={fb.citation} />}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="row inline">
          <button className="btn ghost" disabled={i === 0} onClick={() => setI(i - 1)}>قبلی</button>
          {i < total - 1 ? <button className="btn" style={{ flex: 1 }} onClick={() => setI(i + 1)}>بعدی</button>
            : <button className="btn" style={{ flex: 1 }} onClick={finish}>پایان آزمون</button>}
        </div>
        <div className="dots">{exam.questions.map((x: any, n: number) => (
          <button key={x.id} aria-label={`سؤال ${n + 1}`} className={`${exam.chosen[x.id] != null ? "done" : ""} ${n === i ? "now" : ""}`} onClick={() => setI(n)}>{fa(n + 1)}</button>))}</div>
        {i < total - 1 && <button className="linkbtn" onClick={finish}>پایان آزمون</button>}
      </div>
    </main>
  );
}

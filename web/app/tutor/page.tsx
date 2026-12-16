"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, StateBlock, useLoad } from "@/components/ui";
import { fa } from "@/lib/format";

const ERRORS: Record<string, string> = {
  "The tutor is off while a timed exam is running": "تا آزمون زمان‌دارت تمام نشده، استاد هوشمند خاموش است.",
  "You've reached today's question limit": "سقف پرسش‌های امروزت تمام شد. فردا دوباره بپرس.",
  offline: "اینترنت وصل نیست.",
};

export default function Tutor() {
  const [ctx, setCtx] = useState<{ course?: number; topic?: number; question?: number } | null>(null);
  useEffect(() => {
    const p = new URLSearchParams(location.search);
    setCtx({ course: Number(p.get("course")) || undefined, topic: Number(p.get("topic")) || undefined, question: Number(p.get("question")) || undefined });
  }, []);
  const courses = useLoad<any[]>(() => api("/courses"), []);
  const [course, setCourse] = useState<number | null>(null);
  const current = course ?? ctx?.course ?? courses.data?.find(c => c.enrolled)?.id ?? courses.data?.[0]?.id;
  const past = useLoad<any>(() => (current ? api(`/tutor/history?course_id=${current}`) : Promise.resolve(null)), [current]);
  const q = ctx?.question && (course === null || course === ctx.course) ? `&question_id=${ctx.question}` : "";
  const tp = ctx?.topic && (course === null || course === ctx.course) ? `&topic_id=${ctx.topic}` : "";
  const ideas = useLoad<string[]>(
    () => (current ? api(`/tutor/suggestions?course_id=${current}${tp}${q}`) : Promise.resolve([])), [current, tp, q]);
  const [sent, setSent] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [msg, setMsg] = useState("");
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [past.data, sent]);

  if (courses.error) return <main className="narrow"><ErrorState error={courses.error} retry={courses.reload} /></main>;
  if (!courses.data || !ctx) return <main className="narrow"><Loading /></main>;
  if (!current) return <main className="narrow"><StateBlock icon="?" title="هنوز درسی نیست" /></main>;
  const about = ctx.course === current || course === null ? ctx : {};

  async function ask(message: string) {
    if (!message.trim() || sent) return;
    setSent(message); setText(""); setMsg("");
    try {
      await api("/tutor/ask", { body: { message, course_id: current, topic_id: about.topic ?? null, question_id: about.question ?? null } });
      await past.reload();
    } catch (e: any) { setMsg(ERRORS[e.message] ?? e.message); setText(message); }
    setSent(null);
  }
  return (
    <main className="tutor">
      <div className="tutor-grid">
        <div className="tutor-head stack">
        <h1>استاد هوشمند</h1>
        <select aria-label="درس" value={current} onChange={e => { setCourse(Number(e.target.value)); setCtx({}); }}>
          {courses.data.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select>
        {about.question && <span className="pill">درباره سؤالی که انتخاب کردی</span>}
        </div>
        <div className="chat" aria-live="polite">
          {past.data?.messages.length === 0 && !sent && <p className="muted">هر چیزی از این درس را که نفهمیده‌ای بپرس. جواب‌ها ممکن است خطا داشته باشند.</p>}
          {past.data?.messages.map((m: any, i: number) => (
            <div key={i} className={`bubble ${m.role}`}><bdi>{m.text}</bdi>
              {m.role === "tutor" && !m.grounded && <div className="muted">این جواب از مطالب تأییدشده درس نیامده؛ با کتاب مقایسه‌اش کن.</div>}
            </div>))}
          {sent && <><div className="bubble student"><bdi>{sent}</bdi></div><div className="bubble tutor muted">در حال فکر کردن…</div></>}
          <div ref={end} />
        </div>
        <div className="chips">{ideas.data?.map(s => <button key={s} onClick={() => ask(s)} disabled={!!sent}>{s}</button>)}</div>
        <div className="tutor-ask stack">
        {msg && <p className="error" role="alert">{msg}</p>}
        <form className="row" style={{ flexWrap: "nowrap" }} onSubmit={e => { e.preventDefault(); ask(text); }}>
          <input value={text} onChange={e => setText(e.target.value)} placeholder="سؤالت را بنویس" aria-label="سؤال" maxLength={1000} />
          <button className="btn" disabled={!!sent || text.trim().length < 2}>بپرس</button>
        </form>
        </div>
        {past.data && <span className="muted tutor-left">{fa(past.data.left_today)} پرسش دیگر برای امروز</span>}
      </div>
    </main>
  );
}

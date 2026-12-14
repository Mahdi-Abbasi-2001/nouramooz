"use client";
import { use, useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, StateBlock, useLoad } from "@/components/ui";
import { fa } from "@/lib/format";

function Essay({ e }: { e: any }) {
  const [mine, setMine] = useState<any>(e.mine);
  const [text, setText] = useState("");
  const [again, setAgain] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  async function send(ev: React.FormEvent) {
    ev.preventDefault(); setMsg(""); setBusy(true);
    try { setMine(await api(`/essays/${e.id}/answer`, { body: { text } })); setAgain(false); setText(""); }
    catch (err: any) { setMsg(/exam first/.test(err.message) ? "اول آزمونت را تمام کن." : err.message); }
    setBusy(false);
  }
  return (
    <article className="card">
      <div className="q"><bdi>{e.text}</bdi></div>
      <span className="muted">{e.topic ? `${e.topic} · ` : ""}{fa(e.points)} نمره</span>
      {mine && !again ? <>
        <span className="muted">پاسخ تو</span><p style={{ whiteSpace: "pre-wrap", margin: 0 }}><bdi>{mine.text}</bdi></p>
        {mine.score != null
          ? <div className="explain"><b>نمره تخمینی: {fa(mine.score)} از {fa(mine.points)}</b><div><bdi>{mine.feedback}</bdi></div><span className="muted">تخمین هوش مصنوعی است، نه نمره استاد.</span></div>
          : <span className="muted">نمره تخمینی در دسترس نبود؛ خودت با پاسخ نمونه مقایسه کن.</span>}
        <span className="muted">پاسخ نمونه</span><p style={{ whiteSpace: "pre-wrap", margin: 0 }}><bdi>{mine.model_answer}</bdi></p>
        <div><button className="btn ghost small" onClick={() => setAgain(true)}>دوباره می‌نویسم</button></div>
      </> : <form className="stack" onSubmit={send}>
        <textarea rows={5} value={text} onChange={ev => setText(ev.target.value)} placeholder="پاسخ خودت را بنویس" aria-label="پاسخ" required minLength={3} maxLength={3000} />
        <div><button className="btn small" disabled={busy}>{busy ? "در حال بررسی…" : "ثبت پاسخ"}</button></div>
        {msg && <span className="error">{msg}</span>}
      </form>}
    </article>
  );
}

export default function Essays({ params }: { params: Promise<{ id: string }> }) {
  const id = use(params).id;
  const { data, error, reload } = useLoad<any[]>(() => api(`/courses/${id}/essays`), [id]);
  return (
    <main className="narrow">
      <div className="stack">
        <a href={`/courses/${id}`}>بازگشت به درس</a>
        <h1>سؤال‌های تشریحی</h1>
        {error ? <ErrorState error={error} retry={reload} /> : !data ? <Loading /> :
          data.length === 0 ? <StateBlock icon="?" title="هنوز سؤال تشریحی نداریم" /> : data.map(e => <Essay key={e.id} e={e} />)}
      </div>
    </main>
  );
}

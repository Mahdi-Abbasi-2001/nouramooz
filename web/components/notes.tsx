"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useLoad } from "@/components/ui";
import { fa, faDate } from "@/lib/format";

export const nameFirst = (message: string) => (/name first/.test(message) ? "اول در داشبورد نام خودت را ثبت کن." : message);

/** Report button for a note or a group message. */
export function Report({ kind, id }: { kind: "note" | "message"; id: number }) {
  const [done, setDone] = useState(false);
  if (done) return <span className="muted">گزارش شد</span>;
  return <button className="linkbtn" onClick={() => api(`/reports/${kind}/${id}`, { method: "POST" }).then(() => setDone(true)).catch(() => {})}>گزارش</button>;
}

export function NoteList({ notes, onChanged }: { notes: any[]; onChanged: () => void }) {
  const [msg, setMsg] = useState("");
  async function act(fn: () => Promise<unknown>) {
    setMsg("");
    try { await fn(); onChanged(); } catch (e: any) { setMsg(e.message); }
  }
  return <>
    {notes.map(n => (
      <details className="plan-item" key={n.id}>
        <summary><b>{n.title}</b> <span className="muted">{n.name}{n.topic ? ` · ${n.topic}` : ""} · {fa(n.votes)} نفر مفید دانسته‌اند</span></summary>
        <p style={{ whiteSpace: "pre-wrap", margin: "6px 0" }}><bdi>{n.body}</bdi></p>
        <div className="row">
          <span className="muted">{faDate(n.created_at)}</span>
          <span>
            {n.mine ? <button className="linkbtn" onClick={() => act(() => api(`/notes/${n.id}`, { method: "DELETE" }))}>حذف</button> : <>
              <button className={`btn small ${n.voted ? "" : "ghost"}`} aria-pressed={n.voted} onClick={() => act(() => api(`/notes/${n.id}/vote`, { method: "POST" }))}>مفید بود</button>
              <Report kind="note" id={n.id} /></>}
          </span>
        </div>
      </details>))}
    {msg && <span className="error">{msg}</span>}
  </>;
}

/** Write a note on a topic; topic is chosen from a list when not fixed. */
export function NoteForm({ topicId, topics, groupId, onSaved }: { topicId?: number; topics?: { id: number; title: string }[]; groupId?: number; onSaved: () => void }) {
  const [form, setForm] = useState({ topic: "", title: "", body: "" });
  const [open, setOpen] = useState(false);
  const [msg, setMsg] = useState("");
  async function save(e: React.FormEvent) {
    e.preventDefault(); setMsg("");
    try {
      await api(`/topics/${topicId ?? form.topic}/notes`, { body: { title: form.title, body: form.body, group_id: groupId ?? null } });
      setForm({ topic: "", title: "", body: "" }); setOpen(false); onSaved();
    } catch (err: any) { setMsg(nameFirst(err.message)); }
  }
  if (!open) return <div><button className="btn ghost small" onClick={() => setOpen(true)}>نوشتن یادداشت</button></div>;
  return (
    <form className="stack" onSubmit={save}>
      {!topicId && <select value={form.topic} onChange={e => setForm({ ...form, topic: e.target.value })} aria-label="مبحث" required>
        <option value="">مبحث…</option>{topics?.map(t => <option key={t.id} value={t.id}>{t.title}</option>)}</select>}
      <input value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} placeholder="عنوان" aria-label="عنوان" required minLength={3} maxLength={120} />
      <textarea rows={5} value={form.body} onChange={e => setForm({ ...form, body: e.target.value })} placeholder="به زبان خودت بنویس" aria-label="متن یادداشت" required minLength={10} maxLength={5000} />
      <div className="row" style={{ justifyContent: "flex-start" }}><button className="btn small">انتشار</button><button type="button" className="linkbtn" onClick={() => setOpen(false)}>انصراف</button></div>
      {msg && <span className="error">{msg}</span>}
    </form>
  );
}

export function TopicNotes({ topicId }: { topicId: number }) {
  const { data, reload } = useLoad<any[]>(() => api(`/topics/${topicId}/notes`), [topicId]);
  return (
    <section className="card">
      <h2>یادداشت‌های دانشجویان</h2>
      <span className="muted">نوشته خود دانشجویان است و بازبینی نشده؛ با کتاب مقایسه کن.</span>
      {data && <NoteList notes={data.map(n => ({ ...n, topic: "" }))} onChanged={reload} />}
      <NoteForm topicId={topicId} onSaved={reload} />
    </section>
  );
}

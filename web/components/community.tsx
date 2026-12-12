"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useLoad } from "@/components/ui";
import { faDate } from "@/lib/format";

const ROLE: Record<string, string> = { teacher: "استاد", admin: "مدیر" };

function Author({ p }: { p: any }) {
  return <span className="muted"><b>{p.name}</b> {ROLE[p.role] && <span className="pill">{ROLE[p.role]}</span>} · {faDate(p.created_at)}</span>;
}

function Reply({ topicId, parentId, label, onSent }: { topicId: number; parentId?: number; label: string; onSent: () => void }) {
  const [text, setText] = useState("");
  const [msg, setMsg] = useState("");
  async function send(e: React.FormEvent) {
    e.preventDefault(); setMsg("");
    try { await api(`/topics/${topicId}/posts`, { body: { text, parent_id: parentId ?? null } }); setText(""); onSent(); }
    catch (err: any) { setMsg(/name first/.test(err.message) ? "اول در داشبورد نام خودت را ثبت کن." : err.message); }
  }
  return (
    <form className="stack" onSubmit={send}>
      <div className="row" style={{ flexWrap: "nowrap" }}><input value={text} onChange={e => setText(e.target.value)} placeholder={label} aria-label={label} required minLength={3} /><button className="btn small">ارسال</button></div>
      {msg && <span className="error">{msg}</span>}
    </form>
  );
}

/** One question with its answers. */
export function Thread({ q, onChanged }: { q: any; onChanged: () => void }) {
  const [reported, setReported] = useState<number[]>([]);
  const [msg, setMsg] = useState("");
  async function act(fn: () => Promise<unknown>) {
    setMsg("");
    try { await fn(); onChanged(); } catch (e: any) { setMsg(e.message); }
  }
  const tools = (p: any) => p.mine
    ? <button className="linkbtn" onClick={() => act(() => api(`/posts/${p.id}`, { method: "DELETE" }))}>حذف</button>
    : reported.includes(p.id) ? <span className="muted">گزارش شد</span>
      : <button className="linkbtn" onClick={() => act(async () => { await api(`/posts/${p.id}/report`, { method: "POST" }); setReported([...reported, p.id]); })}>گزارش</button>;
  return (
    <div className="plan-item">
      <div><bdi>{q.text}</bdi></div>
      <div className="row"><Author p={q} />{tools(q)}</div>
      {q.answers.map((a: any) => (
        <div className="answer" key={a.id}>
          {a.accepted && <span className="pill ok">پاسخ پذیرفته‌شده</span>}
          <div><bdi>{a.text}</bdi></div>
          <div className="row"><Author p={a} /><span>
            {q.mine && !a.accepted && <button className="linkbtn" onClick={() => act(() => api(`/posts/${a.id}/accept`, { method: "POST" }))}>این مشکلم را حل کرد</button>}
            {tools(a)}</span></div>
        </div>))}
      <Reply topicId={q.topic_id} parentId={q.id} label="جواب تو" onSent={onChanged} />
      {msg && <span className="error">{msg}</span>}
    </div>
  );
}

export function TopicQuestions({ topicId }: { topicId: number }) {
  const { data, reload } = useLoad<any[]>(() => api(`/topics/${topicId}/posts`), [topicId]);
  return (
    <section className="card">
      <h2>پرسش و پاسخ</h2>
      <span className="muted">سؤالت را درباره این مبحث بپرس؛ هم‌کلاسی‌ها و استاد جواب می‌دهند.</span>
      <Reply topicId={topicId} label="سؤال تو" onSent={reload} />
      {data?.length === 0 && <span className="muted">هنوز کسی چیزی نپرسیده است.</span>}
      {data?.map(q => <Thread key={q.id} q={q} onChanged={reload} />)}
    </section>
  );
}

/** Announcements from the teachers of the student's classes. Hidden when there are none. */
export function MyAnnouncements() {
  const { data } = useLoad<any[]>(() => api("/me/announcements"), []);
  if (!data?.length) return null;
  return (
    <section className="card">
      <h2>اطلاعیه‌ها</h2>
      {data.slice(0, 3).map(a => <div className="plan-item" key={a.id}><bdi>{a.text}</bdi><span className="muted">{a.class} · {faDate(a.created_at)}</span></div>)}
    </section>
  );
}

/** Teacher side: post announcements and answer students' open questions. */
export function ClassCommunity({ classId }: { classId: number }) {
  const sent = useLoad<any[]>(() => api(`/teacher/classes/${classId}/announcements`), [classId]);
  const open = useLoad<any[]>(() => api(`/teacher/classes/${classId}/questions`), [classId]);
  const [text, setText] = useState("");
  const [msg, setMsg] = useState("");
  async function act(fn: () => Promise<unknown>) {
    setMsg("");
    try { await fn(); await sent.reload(); } catch (e: any) { setMsg(e.message); }
  }
  return <>
    <section className="card">
      <h2>اطلاعیه</h2>
      <form className="stack" onSubmit={e => { e.preventDefault(); act(async () => { await api(`/teacher/classes/${classId}/announcements`, { body: { text } }); setText(""); }); }}>
        <textarea rows={2} value={text} onChange={e => setText(e.target.value)} placeholder="پیام برای دانشجویان این کلاس" aria-label="متن اطلاعیه" required minLength={2} />
        <div><button className="btn small">ارسال</button></div>
      </form>
      {msg && <span className="error">{msg}</span>}
      {sent.data?.slice(0, 5).map(a => <div className="plan-item" key={a.id}><bdi>{a.text}</bdi><div className="row"><span className="muted">{faDate(a.created_at)}</span><button className="linkbtn" onClick={() => act(() => api(`/teacher/announcements/${a.id}`, { method: "DELETE" }))}>حذف</button></div></div>)}
    </section>
    {open.data && open.data.length > 0 && <section className="card">
      <h2>پرسش‌های بی‌جواب</h2>
      {open.data.map(q => <div key={q.id}><span className="pill">{q.topic}</span><Thread q={q} onChanged={open.reload} /></div>)}
    </section>}
  </>;
}

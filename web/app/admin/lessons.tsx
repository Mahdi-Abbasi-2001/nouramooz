"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, useLoad } from "@/components/ui";
import { fa } from "@/lib/format";

function Row({ lesson, onSaved }: { lesson: any; onSaved: () => void }) {
  const [open, setOpen] = useState(false);
  const [l, setL] = useState({ summary: lesson.summary, points: lesson.points.join("\n"), pitfalls: lesson.pitfalls.join("\n") });
  const [msg, setMsg] = useState("");
  async function save(status: string) {
    setMsg("");
    try {
      await api(`/admin/lessons/${lesson.topic_id}`, { method: "PUT", body: { summary: l.summary, points: l.points.split("\n"), pitfalls: l.pitfalls.split("\n"), status } });
      onSaved();
    } catch (e: any) { setMsg(e.message); }
  }
  return (
    <div className="plan-item">
      <div className="row"><span><b>{lesson.topic}</b> <span className={`pill ${lesson.status === "published" ? "ok" : ""}`}>{lesson.status === "published" ? "منتشرشده" : "پیش‌نویس"}</span></span>
        <button className="btn ghost small" onClick={() => setOpen(!open)}>{open ? "بستن" : "بازبینی"}</button></div>
      {open && <div className="stack">
        <label className="muted">خلاصه<textarea rows={5} value={l.summary} onChange={e => setL({ ...l, summary: e.target.value })} /></label>
        <label className="muted">نکته‌ها (هر خط یکی)<textarea rows={6} value={l.points} onChange={e => setL({ ...l, points: e.target.value })} /></label>
        <label className="muted">اشتباه‌های رایج<textarea rows={3} value={l.pitfalls} onChange={e => setL({ ...l, pitfalls: e.target.value })} /></label>
        <div className="row" style={{ justifyContent: "flex-start" }}><button className="btn small" onClick={() => save("published")}>انتشار</button><button className="btn ghost small" onClick={() => save("draft")}>ذخیره به‌صورت پیش‌نویس</button></div>
        {msg && <span className="error">{msg}</span>}
      </div>}
    </div>
  );
}

export default function Lessons() {
  const { data, error, reload } = useLoad(async () => ({ lessons: await api("/admin/lessons"), courses: await api("/admin/subjects") }), []);
  const [msg, setMsg] = useState("");
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  async function generate(id: number) {
    setMsg("");
    try { await api(`/admin/courses/${id}/lessons`, { method: "POST" }); setMsg("نوشتن پیش‌نویس‌ها شروع شد. چند دقیقه دیگر «به‌روزرسانی» را بزن."); }
    catch (e: any) { setMsg(e.message); }
  }
  return <>
    <p className="muted">پیش‌نویس‌ها را هوش مصنوعی از سؤال‌های تأییدشده می‌نویسد. دانشجو فقط درسی را می‌بیند که تو بخوانی و منتشر کنی.</p>
    {msg && <p role="status"><b>{msg}</b></p>}
    <div><button className="btn ghost small" onClick={reload}>به‌روزرسانی</button></div>
    {data.courses.map((c: any) => { const mine = data.lessons.filter((l: any) => l.course_id === c.id); return (
      <section className="card" key={c.id}>
        <div className="row"><h2>{c.title}</h2><button className="btn small" onClick={() => generate(c.id)}>نوشتن پیش‌نویس‌ها</button></div>
        <span className="muted">{fa(mine.filter((l: any) => l.status === "published").length)} منتشرشده از {fa(mine.length)}</span>
        {mine.map((l: any) => <Row key={`${l.topic_id}-${l.status}`} lesson={l} onSaved={reload} />)}
      </section>); })}
  </>;
}

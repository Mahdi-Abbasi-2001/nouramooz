"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, useLoad } from "@/components/ui";
import { fa } from "@/lib/format";

const EMPTY = { topic_id: "", text: "", model_answer: "", points: 2, status: "draft" };

function List({ courseId }: { courseId: number }) {
  const { data, error, reload } = useLoad(async () => ({ essays: await api(`/admin/essays?course_id=${courseId}`), topics: await api(`/courses/${courseId}/topics`) }), [courseId]);
  const [form, setForm] = useState<any>(EMPTY);
  const [editing, setEditing] = useState<number | null>(null);
  const [msg, setMsg] = useState("");
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  async function run(fn: () => Promise<unknown>, done: string) {
    setMsg("");
    try { await fn(); setMsg(done); await reload(); return true; } catch (e: any) { setMsg(e.message); return false; }
  }
  async function save(e: React.FormEvent) {
    e.preventDefault();
    const body = { ...form, course_id: courseId, topic_id: form.topic_id ? Number(form.topic_id) : null, points: Number(form.points) };
    if (await run(() => api(editing ? `/admin/essays/${editing}` : "/admin/essays", { method: editing ? "PUT" : "POST", body }), "ذخیره شد")) { setForm(EMPTY); setEditing(null); }
  }
  return <>
    <form className="card" onSubmit={save}>
      <h2>{editing ? "ویرایش سؤال تشریحی" : "سؤال تشریحی جدید"}</h2>
      <textarea rows={2} value={form.text} onChange={e => setForm({ ...form, text: e.target.value })} placeholder="متن سؤال" aria-label="متن سؤال" required minLength={5} />
      <textarea rows={4} value={form.model_answer} onChange={e => setForm({ ...form, model_answer: e.target.value })} placeholder="پاسخ نمونه (نمره‌دهی با این مقایسه می‌شود)" aria-label="پاسخ نمونه" required minLength={5} />
      <div className="row inline">
        <select value={form.topic_id} onChange={e => setForm({ ...form, topic_id: e.target.value })} aria-label="مبحث"><option value="">بدون مبحث</option>{data.topics.map((t: any) => <option key={t.id} value={t.id}>{t.title}</option>)}</select>
        <input type="number" min={1} max={20} value={form.points} onChange={e => setForm({ ...form, points: e.target.value })} aria-label="نمره" />
        <select value={form.status} onChange={e => setForm({ ...form, status: e.target.value })} aria-label="وضعیت"><option value="draft">پیش‌نویس</option><option value="published">منتشر شده</option></select>
      </div>
      <div className="row" style={{ justifyContent: "flex-start" }}><button className="btn small">ذخیره</button>{editing && <button type="button" className="linkbtn" onClick={() => { setEditing(null); setForm(EMPTY); }}>انصراف</button>}</div>
      {msg && <span className="muted" role="status">{msg}</span>}
    </form>
    {data.essays.map((e: any) => (
      <div className="card" key={e.id}>
        <div className="row"><bdi>{e.text}</bdi><span className={`pill ${e.status === "published" ? "ok" : ""}`}>{e.status === "published" ? "منتشر" : "پیش‌نویس"}</span></div>
        <span className="muted">{fa(e.points)} نمره</span>
        <div className="row" style={{ justifyContent: "flex-start" }}>
          <button className="btn ghost small" onClick={() => { setEditing(e.id); setForm({ ...e, topic_id: e.topic_id ?? "" }); window.scrollTo(0, 0); }}>ویرایش</button>
          <button className="linkbtn" onClick={() => run(() => api(`/admin/essays/${e.id}`, { method: "DELETE" }), "حذف شد")}>حذف</button>
        </div>
      </div>))}
  </>;
}

export default function AdminEssays() {
  const { data, error, reload } = useLoad<any[]>(() => api("/admin/subjects"), []);
  const [course, setCourse] = useState(0);
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  return <>
    <select aria-label="درس" value={course} onChange={e => setCourse(Number(e.target.value))}>
      <option value={0}>درس را انتخاب کن…</option>{data.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select>
    {course > 0 && <List key={course} courseId={course} />}
  </>;
}

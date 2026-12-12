"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { openExam } from "@/lib/exam";
import { ErrorState, Loading, Meter, useLoad } from "@/components/ui";
import { fa, pct, utc } from "@/lib/format";

const when = (iso: string) => utc(iso).toLocaleString("fa-IR", { month: "long", day: "numeric", hour: "2-digit", minute: "2-digit" });

const MINE: Record<string, [string, string]> = { new: ["جدید", ""], in_progress: ["نیمه‌کاره", ""], done: ["تحویل شد", "ok"], closed: ["بسته شد", "no"] };

/** The student's assignments, on the dashboard. Hidden when there are none. */
export function MyAssignments() {
  const { data } = useLoad<any[]>(() => api("/me/assignments"), []);
  const [confirm, setConfirm] = useState<number | null>(null);
  const [msg, setMsg] = useState("");
  if (!data || data.length === 0) return null;
  async function start(a: any) {
    if (a.status === "new" && confirm !== a.id) { setConfirm(a.id); return; }
    try { openExam(await api(`/me/assignments/${a.id}/start`, { method: "POST" })); } catch (e: any) { setMsg(e.message); }
  }
  return (
    <section className="card">
      <h2>تکلیف‌های کلاس</h2>
      {data.map(a => { const [label, tone] = MINE[a.status]; return (
        <div className="plan-item" key={a.id}>
          <div className="row"><b>{a.title}</b><span className={`pill ${tone}`}>{label}{a.status === "done" ? `: ${fa(Math.round(a.score))}٪` : ""}</span></div>
          <span className="muted">{a.class} · {fa(a.questions)} سؤال · {fa(a.minutes)} دقیقه · مهلت {when(a.due_at)}</span>
          {(a.status === "new" || a.status === "in_progress") && <div className="row" style={{ justifyContent: "flex-start" }}>
            <button className="btn small" onClick={() => start(a)}>{a.status === "in_progress" ? "ادامه" : confirm === a.id ? "فقط یک بار؛ شروع شود؟" : "شروع"}</button>
          </div>}
        </div>); })}
      {msg && <p className="error" role="alert">{msg}</p>}
    </section>
  );
}

const STATE: Record<string, [string, string]> = { done: ["تحویل داد", "ok"], working: ["در حال پاسخ", ""], unfinished: ["ناتمام", "no"], not_started: ["شروع نکرده", ""], missed: ["از دست داد", "no"] };
const EMPTY = { title: "", count: "10", minutes: "15", due_at: "", topic_id: "", repeated_only: false };

function Results({ id, onDeleted }: { id: number; onDeleted: () => void }) {
  const { data, error, reload } = useLoad(() => api(`/teacher/assignments/${id}`), [id]);
  const [confirm, setConfirm] = useState(false);
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  async function remove() {
    if (!confirm) { setConfirm(true); return; }
    await api(`/teacher/assignments/${id}`, { method: "DELETE" });
    onDeleted();
  }
  return (
    <div className="stack">
      <div className="table"><table><thead><tr><th>دانشجو</th><th>وضعیت</th><th>نمره</th></tr></thead><tbody>
        {data.students.map((s: any) => { const [l, t] = STATE[s.status]; return <tr key={s.id}><td>{s.name}</td><td><span className={`pill ${t}`}>{l}</span></td><td>{s.score == null ? "—" : `${fa(Math.round(s.score))}٪`}</td></tr>; })}
      </tbody></table></div>
      {data.hardest.some((q: any) => q.correct_share != null) && <>
        <b>سخت‌ترین سؤال‌ها برای کلاس</b>
        {data.hardest.map((q: any, i: number) => <div key={i}><div className="row"><bdi>{q.text}</bdi><span className="muted">{pct(q.correct_share)} درست</span></div><Meter value={q.correct_share ?? 0} /></div>)}
      </>}
      <div className="row" style={{ justifyContent: "flex-start" }}>
        <button className="btn ghost small" onClick={reload}>به‌روزرسانی</button>
        <button className="btn ghost small" onClick={remove}>{confirm ? "مطمئنی؟ دوباره بزن" : "حذف تکلیف"}</button>
      </div>
    </div>
  );
}

/** A teacher's assignments for one class: set a new one and follow the results. */
export function ClassAssignments({ classId, courseId }: { classId: number; courseId: number }) {
  const list = useLoad<any[]>(() => api(`/teacher/classes/${classId}/assignments`), [classId]);
  const topics = useLoad<any[]>(() => api(`/courses/${courseId}/topics`), [courseId]);
  const [form, setForm] = useState(EMPTY);
  const [open, setOpen] = useState<number | null>(null);
  const [msg, setMsg] = useState("");
  async function create(e: React.FormEvent) {
    e.preventDefault(); setMsg("");
    try {
      await api(`/teacher/classes/${classId}/assignments`, { body: {
        title: form.title, count: Number(form.count), minutes: Number(form.minutes), due_at: new Date(form.due_at).toISOString(),
        topic_id: form.topic_id ? Number(form.topic_id) : null, repeated_only: form.repeated_only } });
      setForm(EMPTY); setMsg("تکلیف ثبت شد"); list.reload();
    } catch (err: any) { setMsg(err.message); }
  }
  const set = (patch: object) => setForm({ ...form, ...patch });
  return (
    <section className="card">
      <h2>تکلیف‌ها</h2>
      <form className="stack" onSubmit={create}>
        <input value={form.title} onChange={e => set({ title: e.target.value })} placeholder="عنوان تکلیف" aria-label="عنوان تکلیف" required />
        <div className="row inline">
          <label className="muted">تعداد سؤال<input type="number" min={1} max={60} value={form.count} onChange={e => set({ count: e.target.value })} required /></label>
          <label className="muted">زمان (دقیقه)<input type="number" min={1} max={180} value={form.minutes} onChange={e => set({ minutes: e.target.value })} required /></label>
          <label className="muted">مهلت<input type="datetime-local" value={form.due_at} onChange={e => set({ due_at: e.target.value })} required /></label>
        </div>
        <div className="row inline">
          <select value={form.topic_id} onChange={e => set({ topic_id: e.target.value })} aria-label="مبحث"><option value="">همه مباحث</option>{topics.data?.map(t => <option key={t.id} value={t.id}>{t.title}</option>)}</select>
          <label className="muted"><input type="checkbox" style={{ width: "auto" }} checked={form.repeated_only} onChange={e => set({ repeated_only: e.target.checked })} /> فقط سؤال‌های پرتکرار</label>
          <button className="btn small">ثبت تکلیف</button>
        </div>
        {msg && <span className="muted" role="status">{msg}</span>}
      </form>
      {list.data?.map(a => (
        <div className="plan-item" key={a.id}>
          <div className="row"><b>{a.title}</b><span className="pill">{fa(a.submitted)} از {fa(a.students)} تحویل</span></div>
          <span className="muted">{fa(a.questions)} سؤال · {fa(a.minutes)} دقیقه · مهلت {when(a.due_at)}{a.average_score != null ? ` · میانگین ${fa(Math.round(a.average_score))}٪` : ""}</span>
          <div className="row" style={{ justifyContent: "flex-start" }}><button className="btn ghost small" onClick={() => setOpen(open === a.id ? null : a.id)}>{open === a.id ? "بستن" : "نتایج"}</button></div>
          {open === a.id && <Results id={a.id} onDeleted={() => { setOpen(null); list.reload(); }} />}
        </div>))}
    </section>
  );
}

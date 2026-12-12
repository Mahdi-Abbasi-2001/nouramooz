"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, StateBlock, useLoad } from "@/components/ui";
import { fa } from "@/lib/format";

const STATUS: Record<string, [string, string]> = { approved: ["تأییدشده", "ok"], pending: ["در انتظار", ""], rejected: ["بایگانی", "no"] };
const EMPTY = { course_id: "", text: "", options: ["", "", "", ""], correct_index: 0 as number | null, term: "", topic_id: null as number | null, status: "approved" };

function Form({ initial, courses, onClose, onSaved }: { initial: any; courses: any[]; onClose: () => void; onSaved: () => void }) {
  const [q, setQ] = useState<any>(initial);
  const [error, setError] = useState("");
  const topics = useLoad<any[]>(() => (q.course_id ? api(`/courses/${q.course_id}/topics`) : Promise.resolve([])), [q.course_id]);
  const set = (patch: object) => setQ({ ...q, ...patch });
  async function save(e: React.FormEvent) {
    e.preventDefault(); setError("");
    const body: any = { course_id: Number(q.course_id), text: q.text, options: q.options, correct_index: q.correct_index, term: q.term, topic_id: q.topic_id };
    try {
      if (q.id) await api(`/admin/questions/${q.id}`, { method: "PATCH", body: { ...body, status: q.status } });
      else await api("/admin/questions", { body });
      onSaved();
    } catch (err: any) { setError(err.message); }
  }
  return (
    <form className="card" onSubmit={save}>
      <b>{q.id ? "ویرایش سؤال" : "سؤال جدید"}</b>
      <div className="row inline">
        <select value={q.course_id ?? ""} onChange={e => set({ course_id: e.target.value, topic_id: null })} aria-label="درس" required>
          <option value="">درس…</option>{courses.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select>
        <select value={q.topic_id ?? ""} onChange={e => set({ topic_id: e.target.value ? Number(e.target.value) : null })} aria-label="مبحث">
          <option value="">بدون مبحث</option>{topics.data?.map(t => <option key={t.id} value={t.id}>{t.title}</option>)}</select>
        <input value={q.term} onChange={e => set({ term: e.target.value })} placeholder="ترم" aria-label="ترم" />
        {q.id && <select value={q.status} onChange={e => set({ status: e.target.value })} aria-label="وضعیت">{Object.entries(STATUS).map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}</select>}
      </div>
      <textarea rows={3} dir="auto" value={q.text} onChange={e => set({ text: e.target.value })} placeholder="متن سؤال" aria-label="متن سؤال" required />
      {[0, 1, 2, 3].map(i => (
        <div className="row" style={{ flexWrap: "nowrap" }} key={i}>
          <input type="radio" style={{ width: 20 }} checked={q.correct_index === i} onChange={() => set({ correct_index: i })} aria-label={`گزینه ${i + 1} درست است`} />
          <input dir="auto" value={q.options[i] ?? ""} onChange={e => set({ options: [0, 1, 2, 3].map(k => (k === i ? e.target.value : q.options[k] ?? "")) })} placeholder={`گزینه ${fa(i + 1)}`} aria-label={`گزینه ${i + 1}`} />
        </div>))}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row"><button className="btn">ذخیره</button><button type="button" className="btn ghost" onClick={onClose}>انصراف</button></div>
    </form>
  );
}

export default function Bank() {
  const [filter, setFilter] = useState({ course_id: "", status: "", term: "", q: "" });
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [editing, setEditing] = useState<any>(null);
  const [confirm, setConfirm] = useState<number | null>(null);
  const [msg, setMsg] = useState("");
  const courses = useLoad<any[]>(() => api("/courses"), []);
  const bank = useLoad(() => {
    const p = new URLSearchParams({ offset: String(page * 30), limit: "30" });
    for (const [k, v] of Object.entries(filter)) if (v) p.set(k, v);
    return api(`/admin/bank?${p}`);
  }, [filter, page]);
  const change = (patch: object) => { setPage(0); setFilter({ ...filter, ...patch }); };
  async function remove(id: number) {
    if (confirm !== id) { setConfirm(id); return; }
    try { const r = await api(`/admin/questions/${id}`, { method: "DELETE" }); setMsg(r.archived ? "دانشجویان به آن پاسخ داده‌اند، پس بایگانی شد" : "حذف شد"); bank.reload(); }
    catch (e: any) { setMsg(e.message); }
    setConfirm(null);
  }
  return <>
    <form className="card" onSubmit={e => { e.preventDefault(); change({ q: search }); }}>
      <div className="row inline">
        <select value={filter.course_id} onChange={e => change({ course_id: e.target.value, term: "" })} aria-label="درس"><option value="">همه درس‌ها</option>{courses.data?.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select>
        <select value={filter.status} onChange={e => change({ status: e.target.value })} aria-label="وضعیت"><option value="">همه وضعیت‌ها</option>{Object.entries(STATUS).map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}</select>
        <select value={filter.term} onChange={e => change({ term: e.target.value })} aria-label="ترم"><option value="">همه ترم‌ها</option>{bank.data?.terms.map((t: string) => <option key={t} value={t}>{fa(t)}</option>)}</select>
        <input value={search} onChange={e => setSearch(e.target.value)} placeholder="جست‌وجو در متن" aria-label="جست‌وجو" />
        <button className="btn small">جست‌وجو</button>
        <button type="button" className="btn ghost small" onClick={() => setEditing({ ...EMPTY, course_id: filter.course_id })}>سؤال جدید</button>
      </div>
    </form>
    {msg && <p role="status"><b>{msg}</b></p>}
    {editing && <Form key={editing.id ?? "new"} initial={editing} courses={courses.data || []} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); setMsg("ذخیره شد"); bank.reload(); }} />}
    {bank.error ? <ErrorState error={bank.error} retry={bank.reload} /> : !bank.data ? <Loading /> : bank.data.items.length === 0 ? <StateBlock icon="?" title="سؤالی پیدا نشد" /> : <>
      <span className="muted">{fa(bank.data.total)} سؤال</span>
      {bank.data.items.map((q: any) => { const [label, tone] = STATUS[q.status]; return (
        <div className="card" key={q.id}>
          <div className="row"><span className="muted">{q.term ? `ترم ${fa(q.term)}` : "بدون ترم"}{q.number ? ` · سؤال ${fa(q.number)}` : ""}</span><span className={`pill ${tone}`}>{label}</span></div>
          <div className="q"><bdi>{q.text}</bdi></div>
          <ol style={{ margin: 0, paddingInlineStart: 22 }}>{q.options.map((o: string, i: number) => <li key={i} style={{ fontWeight: q.correct_index === i ? 700 : 400, color: q.correct_index === i ? "var(--good)" : undefined }}><bdi>{o || "(خالی)"}</bdi>{q.correct_index === i ? " ✓" : ""}</li>)}</ol>
          <div className="row" style={{ justifyContent: "flex-start" }}>
            <button className="btn ghost small" onClick={() => { setEditing(q); window.scrollTo({ top: 0, behavior: "smooth" }); }}>ویرایش</button>
            <button className="btn ghost small" onClick={() => remove(q.id)}>{confirm === q.id ? "مطمئنی؟ دوباره بزن" : "حذف"}</button>
          </div>
        </div>); })}
      <div className="row"><button className="btn ghost small" disabled={page === 0} onClick={() => setPage(page - 1)}>قبلی</button>
        <span className="muted">صفحه {fa(page + 1)} از {fa(Math.max(1, Math.ceil(bank.data.total / 30)))}</span>
        <button className="btn ghost small" disabled={(page + 1) * 30 >= bank.data.total} onClick={() => setPage(page + 1)}>بعدی</button></div>
    </>}
  </>;
}

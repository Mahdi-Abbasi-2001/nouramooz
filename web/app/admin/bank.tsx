"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, StateBlock, useLoad } from "@/components/ui";
import { fa } from "@/lib/format";

const STATUS: Record<string, [string, string]> = { approved: ["تأییدشده", "ok"], pending: ["در انتظار", ""], rejected: ["بایگانی", "no"] };
const EMPTY = { course_id: "", text: "", options: ["", "", "", ""], correct_index: 0 as number | null, term: "", topic_id: null as number | null, status: "approved" };

function Form({ initial, onClose, onSaved }: { initial: any; onClose: () => void; onSaved: () => void }) {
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

function Upload({ courseId, onClose }: { courseId: number; onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  async function send(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault(); setBusy(true); setError("");
    const form = new FormData(e.currentTarget);
    form.set("course_id", String(courseId));
    try { await api("/admin/papers", { form }); setDone(true); }
    catch (err: any) { setError(err.message === "offline" ? "اینترنت وصل نیست." : err.message); }
    setBusy(false);
  }
  if (done) return (
    <div className="card">
      <b>فایل دریافت شد و پردازش در پس‌زمینه ادامه دارد.</b>
      <span className="muted">لازم نیست منتظر بمانی. سؤال‌های جدید با وضعیت «در انتظار» به بانک اضافه می‌شوند.</span>
      <div className="row" style={{ justifyContent: "flex-start" }}><a className="btn small" href="#jobs">دیدن کارهای پردازش</a><button className="btn ghost small" onClick={onClose}>بستن</button></div>
    </div>
  );
  return (
    <form className="card" onSubmit={send}>
      <b>افزودن از جزوه (PDF یا عکس)</b>
      <span className="muted">سؤال‌هایی که برای همان ترم در بانک هستند دوباره اضافه نمی‌شوند.</span>
      <input type="file" name="file" accept=".pdf,.png,.jpg,.jpeg" aria-label="فایل" required />
      <input name="term" placeholder="ترم (برای جزوه لازم نیست، خودش تشخیص می‌دهد)" aria-label="ترم" />
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row" style={{ justifyContent: "flex-start" }}><button className="btn" disabled={busy}>{busy ? "در حال ارسال فایل…" : "شروع پردازش"}</button><button type="button" className="btn ghost" onClick={onClose}>انصراف</button></div>
    </form>
  );
}

function BulkApprove({ courseId, pending, onDone }: { courseId: number; pending: number; onDone: (msg: string) => void }) {
  const preview = useLoad(() => api(`/admin/courses/${courseId}/bulk-approve`), [courseId, pending]);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const p = preview.data;
  if (!p || p.ready + p.incomplete + p.conflicting === 0) return null;
  async function run() {
    if (!confirm) { setConfirm(true); return; }
    setBusy(true);
    try { const r = await api(`/admin/courses/${courseId}/bulk-approve`, { method: "POST" }); onDone(`${fa(r.approved)} سؤال تأیید شد`); preview.reload(); }
    catch (e: any) { onDone(e.message); }
    setBusy(false); setConfirm(false);
  }
  return (
    <div className="card">
      <b>تأیید گروهی</b>
      <span className="muted">{fa(p.ready)} سؤال کامل است (متن، چهار گزینه و کلید). {fa(p.incomplete)} سؤال ناقص و {fa(p.conflicting)} سؤال با کلید ناهمخوان برای بررسی دستی می‌ماند.</span>
      <span className="muted">«کامل» یعنی چیزی جا نیفتاده؛ درستی متن و کلید بررسی نشده است.</span>
      {p.ready > 0 && <div className="row" style={{ justifyContent: "flex-start" }}>
        <button className="btn small" onClick={run} disabled={busy}>{confirm ? `${fa(p.ready)} سؤال برای دانشجویان منتشر شود؟` : "تأیید سؤال‌های کامل"}</button>
        {confirm && <button className="btn ghost small" onClick={() => setConfirm(false)}>انصراف</button>}
      </div>}
    </div>
  );
}

function SubjectBank({ subject, onChanged }: { subject: any; onChanged: () => void }) {
  const [filter, setFilter] = useState({ status: "", term: "", q: "" });
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [editing, setEditing] = useState<any>(null);
  const [uploading, setUploading] = useState(false);
  const [confirm, setConfirm] = useState<number | null>(null);
  const [msg, setMsg] = useState("");
  const bank = useLoad(() => {
    const p = new URLSearchParams({ course_id: String(subject.id), offset: String(page * 30), limit: "30" });
    for (const [k, v] of Object.entries(filter)) if (v) p.set(k, v);
    return api(`/admin/bank?${p}`);
  }, [subject.id, filter, page]);
  const change = (patch: object) => { setPage(0); setFilter({ ...filter, ...patch }); };
  const refresh = () => { bank.reload(); onChanged(); };
  async function remove(id: number) {
    if (confirm !== id) { setConfirm(id); return; }
    try { const r = await api(`/admin/questions/${id}`, { method: "DELETE" }); setMsg(r.archived ? "دانشجویان به آن پاسخ داده‌اند، پس بایگانی شد" : "حذف شد"); refresh(); }
    catch (e: any) { setMsg(e.message); }
    setConfirm(null);
  }
  async function approve(id: number) {
    try { await api(`/admin/questions/${id}`, { method: "PATCH", body: { status: "approved" } }); setMsg("تأیید شد"); refresh(); }
    catch (e: any) { setMsg(/4 options/.test(e.message) ? "اول هر چهار گزینه را کامل کن" : e.message); }
  }
  return <>
    <div className="row">
      <a href="#bank">→ همه درس‌ها</a>
      <div className="row">
        <button className="btn small" onClick={() => { setEditing({ ...EMPTY, course_id: subject.id }); setUploading(false); }}>سؤال جدید</button>
        <button className="btn ghost small" onClick={() => { setUploading(true); setEditing(null); }}>افزودن از جزوه</button>
      </div>
    </div>
    <h2>{subject.title}</h2>
    {uploading && <Upload courseId={subject.id} onClose={() => setUploading(false)} />}
    {editing && <Form key={editing.id ?? "new"} initial={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); setMsg("ذخیره شد"); refresh(); }} />}
    <BulkApprove courseId={subject.id} pending={subject.pending} onDone={m => { setMsg(m); refresh(); }} />
    <form className="card" onSubmit={e => { e.preventDefault(); change({ q: search }); }}>
      <div className="row inline">
        <select value={filter.status} onChange={e => change({ status: e.target.value })} aria-label="وضعیت"><option value="">همه وضعیت‌ها</option>{Object.entries(STATUS).map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}</select>
        <select value={filter.term} onChange={e => change({ term: e.target.value })} aria-label="ترم"><option value="">همه ترم‌ها</option>{bank.data?.terms.map((t: string) => <option key={t} value={t}>{fa(t)}</option>)}</select>
        <input value={search} onChange={e => setSearch(e.target.value)} placeholder="جست‌وجو در متن" aria-label="جست‌وجو" />
        <button className="btn small">جست‌وجو</button>
      </div>
    </form>
    {msg && <p role="status"><b>{msg}</b></p>}
    {bank.error ? <ErrorState error={bank.error} retry={bank.reload} /> : !bank.data ? <Loading /> : bank.data.items.length === 0 ? <StateBlock icon="?" title="سؤالی پیدا نشد" /> : <>
      <span className="muted">{fa(bank.data.total)} سؤال</span>
      {bank.data.items.map((q: any) => { const [label, tone] = STATUS[q.status]; return (
        <div className="card" key={q.id}>
          <div className="row"><span className="muted">{q.term ? `ترم ${fa(q.term)}` : "بدون ترم"}{q.number ? ` · سؤال ${fa(q.number)}` : ""}</span><span className={`pill ${tone}`}>{label}</span></div>
          <div className="q"><bdi>{q.text}</bdi></div>
          <ol style={{ margin: 0, paddingInlineStart: 22 }}>{q.options.map((o: string, i: number) => <li key={i} style={{ fontWeight: q.correct_index === i ? 700 : 400, color: q.correct_index === i ? "var(--good)" : undefined }}><bdi>{o || "(خالی)"}</bdi>{q.correct_index === i ? " ✓" : ""}</li>)}</ol>
          <div className="row" style={{ justifyContent: "flex-start" }}>
            {q.status !== "approved" && <button className="btn small" onClick={() => approve(q.id)}>تأیید</button>}
            <button className="btn ghost small" onClick={() => { setEditing(q); setUploading(false); window.scrollTo({ top: 0, behavior: "smooth" }); }}>ویرایش</button>
            <button className="btn ghost small" onClick={() => remove(q.id)}>{confirm === q.id ? "مطمئنی؟ دوباره بزن" : "حذف"}</button>
          </div>
        </div>); })}
      <div className="row"><button className="btn ghost small" disabled={page === 0} onClick={() => setPage(page - 1)}>قبلی</button>
        <span className="muted">صفحه {fa(page + 1)} از {fa(Math.max(1, Math.ceil(bank.data.total / 30)))}</span>
        <button className="btn ghost small" disabled={(page + 1) * 30 >= bank.data.total} onClick={() => setPage(page + 1)}>بعدی</button></div>
    </>}
  </>;
}

/** Pick a subject, then manage its questions. The chosen subject is in the address (#bank-3). */
export default function Bank() {
  const [id, setId] = useState<number | null>(null);
  const [course, setCourse] = useState({ code: "", title: "" });
  const [msg, setMsg] = useState("");
  const subjects = useLoad<any[]>(() => api("/admin/subjects"), []);
  useEffect(() => {
    const read = () => setId(Number(location.hash.split("-")[1]) || null);
    read(); window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);
  if (subjects.error) return <ErrorState error={subjects.error} retry={subjects.reload} />;
  if (!subjects.data) return <Loading />;
  const subject = subjects.data.find(s => s.id === id);
  if (subject) return <SubjectBank key={subject.id} subject={subject} onChanged={subjects.reload} />;

  async function add(e: React.FormEvent) {
    e.preventDefault(); setMsg("");
    try { const r = await api("/admin/courses", { body: course }); setCourse({ code: "", title: "" }); await subjects.reload(); location.hash = `bank-${r.id}`; }
    catch { setMsg("درسی با این کد وجود دارد یا اطلاعات کامل نیست."); }
  }
  return <>
    <div className="grid3">{subjects.data.map(s => (
      <a className="card" key={s.id} href={`#bank-${s.id}`} style={{ color: "inherit" }}>
        <h2>{s.title}</h2>
        <span className="muted">کد <bdi>{s.code}</bdi> · <bdi>{fa(s.terms)} ترم</bdi></span>
        <div className="row" style={{ justifyContent: "flex-start" }}><span className="pill ok">{fa(s.approved)} تأییدشده</span>{s.pending > 0 && <span className="pill">{fa(s.pending)} در انتظار</span>}</div>
      </a>))}</div>
    {subjects.data.length === 0 && <StateBlock icon="+" title="هنوز درسی نیست" />}
    <form className="card" onSubmit={add}>
      <b>درس جدید</b>
      <div className="row inline">
        <input value={course.title} onChange={e => setCourse({ ...course, title: e.target.value })} placeholder="نام درس" aria-label="نام درس" required />
        <input value={course.code} onChange={e => setCourse({ ...course, code: e.target.value })} placeholder="کد درس" aria-label="کد درس" required />
        <button className="btn">افزودن</button>
      </div>
      {msg && <span className="error">{msg}</span>}
    </form>
  </>;
}

"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, Meter, useLoad } from "@/components/ui";
import { fa } from "@/lib/format";

const STATUS: Record<string, [string, string]> = { queued: ["در صف", ""], running: ["در حال خواندن", ""], done: ["تمام شد", "ok"], failed: ["ناموفق", "no"], cancelled: ["لغو شد", "no"] };
const active = (j: any) => j && (j.status === "queued" || j.status === "running");

/** Progress of one textbook being read; also listed on the jobs page. */
export function BookJobCard({ job, onChanged }: { job: any; onChanged: () => void }) {
  const [msg, setMsg] = useState("");
  const [label, tone] = STATUS[job.status];
  async function act(what: "cancel" | "retry") {
    setMsg("");
    try { await api(`/admin/book-jobs/${job.id}/${what}`, { method: "POST" }); onChanged(); } catch (e: any) { setMsg(e.message); }
  }
  return (
    <div className="card">
      <div className="row"><b>کتاب {job.course}: <bdi>{job.file_name}</bdi></b><span className={`pill ${tone}`}>{label}</span></div>
      {job.total_pages > 0 && <>
        <Meter value={job.done_pages / job.total_pages} />
        <span className="muted">{fa(job.done_pages)} از {fa(job.total_pages)} صفحه · {fa(job.ocr_pages)} صفحه با OCR · {fa(job.empty_pages)} بدون متن</span>
      </>}
      {job.error && <span className="error"><bdi>{job.error.slice(0, 240)}</bdi></span>}
      {msg && <span className="error">{msg}</span>}
      <div className="row" style={{ justifyContent: "flex-start" }}>
        {active(job) && <button className="btn ghost small" onClick={() => act("cancel")}>لغو</button>}
        {(job.status === "failed" || job.status === "cancelled") && <button className="btn small" onClick={() => act("retry")}>تلاش دوباره</button>}
      </div>
    </div>
  );
}

function Pages({ courseId, pages, onChanged }: { courseId: number; pages: number[]; onChanged: () => void }) {
  const [page, setPage] = useState(pages[0]);
  const [text, setText] = useState<string | null>(null);
  const [msg, setMsg] = useState("");
  const [confirm, setConfirm] = useState(false);
  const url = `/admin/courses/${courseId}/book`;
  useEffect(() => {
    let current = true;
    setText(null); setMsg("");
    api(`${url}/pages/${page}`).then(r => current && setText(r.text)).catch(e => current && setMsg(e.message));
    return () => { current = false; };
  }, [url, page]);
  async function run(fn: () => Promise<unknown>, done: string) {
    setMsg("");
    try { await fn(); setMsg(done); onChanged(); } catch (e: any) { setMsg(e.message); }
  }
  const at = pages.indexOf(page);
  return (
    <section className="card">
      <h2>متن خوانده‌شده</h2>
      <span className="muted">{fa(pages.length)} صفحه. چند صفحه را با کتاب مقایسه کن، به‌ویژه شماره صفحه را.</span>
      <div className="row" style={{ justifyContent: "flex-start" }}>
        <button className="btn ghost small" disabled={at <= 0} onClick={() => setPage(pages[at - 1])}>قبلی</button>
        <select aria-label="شماره صفحه" style={{ width: "auto" }} value={page} onChange={e => setPage(Number(e.target.value))}>
          {pages.map(p => <option key={p} value={p}>صفحه {fa(p)}</option>)}</select>
        <button className="btn ghost small" disabled={at === pages.length - 1} onClick={() => setPage(pages[at + 1])}>بعدی</button>
      </div>
      {text === null ? <Loading /> : <textarea rows={14} aria-label="متن صفحه" value={text} onChange={e => setText(e.target.value)} />}
      <div className="row">
        <button className="btn small" disabled={!text?.trim()} onClick={() => run(() => api(`${url}/pages/${page}`, { method: "PUT", body: { text } }), "ذخیره شد")}>ذخیره اصلاح</button>
        <button className="linkbtn" onClick={() => confirm ? run(() => api(url, { method: "DELETE" }), "کتاب حذف شد") : setConfirm(true)}>{confirm ? "مطمئنی؟ دوباره بزن" : "حذف کل کتاب"}</button>
      </div>
      {msg && <span className="muted" role="status">{msg}</span>}
    </section>
  );
}

function CourseBook({ courseId }: { courseId: number }) {
  const { data, error, reload } = useLoad(() => api(`/admin/courses/${courseId}/book`), [courseId]);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const running = active(data?.job);
  useEffect(() => {
    if (!running) return;
    const t = setInterval(reload, 4000);
    return () => clearInterval(t);
  }, [running, reload]);
  async function upload(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault(); setMsg(""); setBusy(true);
    const el = e.currentTarget;
    try { await api(`/admin/courses/${courseId}/book/file`, { form: new FormData(el) }); el.reset(); await reload(); }
    catch (err: any) { setMsg(err.message === "offline" ? "اینترنت وصل نیست." : err.message); }
    setBusy(false);
  }
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  return <>
    {data.job && <BookJobCard job={data.job} onChanged={reload} />}
    {!running && <form className="card" onSubmit={upload}>
      <h2>{data.pages.length ? "جایگزینی کتاب" : "افزودن کتاب"}</h2>
      <span className="muted">فقط کتابی را بارگذاری کن که اجازه استفاده از آن را داری. دانشجو متن کتاب را نمی‌بیند؛ فقط شماره صفحه در توضیح‌ها می‌آید.</span>
      <input type="file" name="file" accept="application/pdf" aria-label="فایل PDF کتاب" required />
      <label className="row" style={{ justifyContent: "flex-start" }}>صفحه ۱ کتاب، چندمین صفحه فایل است؟
        <input type="number" name="first_page" min={1} defaultValue={1} style={{ width: 90 }} dir="ltr" required /></label>
      <label className="row muted" style={{ justifyContent: "flex-start" }}><input type="checkbox" name="force_ocr" value="true" style={{ width: "auto" }} />همه صفحه‌ها با OCR خوانده شوند (اگر متن به‌هم‌ریخته درآمد)</label>
      <button className="btn" disabled={busy}>{busy ? "در حال بارگذاری…" : "بارگذاری و خواندن"}</button>
      {msg && <span className="error">{msg}</span>}
    </form>}
    {data.pages.length > 0 && !running && <Pages key={data.pages.join()} courseId={courseId} pages={data.pages} onChanged={reload} />}
  </>;
}

export default function Textbook() {
  const { data, error, reload } = useLoad<any[]>(() => api("/admin/subjects"), []);
  const [course, setCourse] = useState(0);
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  return <>
    <select aria-label="درس" value={course} onChange={e => setCourse(Number(e.target.value))}>
      <option value={0}>درس را انتخاب کن…</option>{data.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select>
    {course > 0 && <CourseBook key={course} courseId={course} />}
  </>;
}

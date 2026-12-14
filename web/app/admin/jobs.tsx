"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, Meter, StateBlock, useLoad } from "@/components/ui";
import { fa, utc } from "@/lib/format";
import { BookJobCard } from "./textbook";

const STATUS: Record<string, [string, string]> = { queued: ["در صف", ""], running: ["در حال پردازش", ""], done: ["تمام شد", "ok"], failed: ["ناموفق", "no"], cancelled: ["لغو شد", "no"] };
const when = (iso: string) => utc(iso).toLocaleString("fa-IR", { month: "long", day: "numeric", hour: "2-digit", minute: "2-digit" });

/** Every booklet being parsed or already parsed, refreshed while something is running. */
export default function Jobs() {
  const { data, error, reload } = useLoad<any[]>(() => api("/admin/jobs"), []);
  const [msg, setMsg] = useState("");
  const books = useLoad<any[]>(() => api("/admin/book-jobs"), []);
  const running = (j: any) => j.status === "queued" || j.status === "running";
  const active = data?.some(running) || books.data?.some(running);
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => { reload(); books.reload(); }, 4000);
    return () => clearInterval(timer);
  }, [active, reload, books.reload]);
  async function act(id: number, what: "cancel" | "retry") {
    setMsg("");
    try { await api(`/admin/jobs/${id}/${what}`, { method: "POST" }); reload(); } catch (e: any) { setMsg(e.message); }
  }
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  if (data.length === 0 && !books.data?.length) return <StateBlock icon="+" title="هنوز فایلی پردازش نشده"><a className="btn" href="#bank">رفتن به بانک سؤال</a></StateBlock>;
  return <>
    {msg && <p className="error">{msg}</p>}
    {books.data?.map(j => <BookJobCard key={j.id} job={j} onChanged={books.reload} />)}
    {data.map(j => { const [label, tone] = STATUS[j.status]; return (
      <div className="card" key={j.id}>
        <div className="row"><b><bdi>{j.file_name}</bdi></b><span className={`pill ${tone}`}>{label}</span></div>
        <span className="muted">{j.course ?? "درس نامشخص"} · {when(j.created_at)}</span>
        {j.status === "running" && j.total_exams === 0 && <span className="muted">در حال خواندن صفحه‌ها…</span>}
        {j.total_exams > 0 && <>
          <Meter value={j.done_exams / j.total_exams} />
          <span className="muted">{fa(j.done_exams)} از {fa(j.total_exams)} آزمون · {fa(j.added)} سؤال جدید · {fa(j.skipped)} تکراری (اضافه نشد)</span>
        </>}
        {j.error && <span className="error"><bdi>{j.error.slice(0, 240)}</bdi></span>}
        <div className="row" style={{ justifyContent: "flex-start" }}>
          {(j.status === "queued" || j.status === "running") && <button className="btn ghost small" onClick={() => act(j.id, "cancel")}>لغو</button>}
          {(j.status === "failed" || j.status === "cancelled") && <button className="btn small" onClick={() => act(j.id, "retry")}>تلاش دوباره</button>}
          {j.course_id && j.added > 0 && <a className="btn ghost small" href={`#bank-${j.course_id}`}>دیدن سؤال‌ها</a>}
        </div>
      </div>); })}
  </>;
}

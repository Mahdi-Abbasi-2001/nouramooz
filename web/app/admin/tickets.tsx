"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, StateBlock, useLoad } from "@/components/ui";
import { faDate } from "@/lib/format";

export default function AdminTickets() {
  const [status, setStatus] = useState("open");
  const load = useLoad<any[]>(() => api(`/admin/tickets?status=${status}`), [status]);
  const [replies, setReplies] = useState<Record<number, string>>({});
  const [msg, setMsg] = useState("");
  async function decide(id: number, next: string) {
    setMsg("");
    try { await api(`/admin/tickets/${id}`, { method: "PATCH", body: { status: next, reply: replies[id] ?? "" } }); setMsg("ثبت شد"); load.reload(); }
    catch (e: any) { setMsg(e.message); }
  }
  return <>
    <div className="chips">{[["open", "باز"], ["done", "انجام‌شده"], ["rejected", "ردشده"]].map(([k, l]) => <button key={k} className={status === k ? "on" : ""} onClick={() => setStatus(k)}>{l}</button>)}</div>
    {msg && <p role="status"><b>{msg}</b></p>}
    {load.error ? <ErrorState error={load.error} retry={load.reload} /> : !load.data ? <Loading /> : load.data.length === 0 ? <StateBlock icon="✓" title="درخواستی نیست" /> :
      load.data.map(t => (
        <div className="card" key={t.id}>
          <div className="row"><b>{t.course_name}</b><span className="pill">{t.role === "teacher" ? "استاد" : "دانشجو"}</span></div>
          {t.message && <span>{t.message}</span>}
          <span className="muted">{t.name || "بدون نام"} · <bdi>{t.phone}</bdi> · {faDate(t.created_at)}</span>
          {t.status === "open" ? <>
            <textarea rows={2} value={replies[t.id] ?? ""} onChange={e => setReplies({ ...replies, [t.id]: e.target.value })} placeholder="پاسخ (اختیاری)" aria-label="پاسخ" />
            <div className="row" style={{ justifyContent: "flex-start" }}><button className="btn small" onClick={() => decide(t.id, "done")}>انجام شد</button><button className="btn ghost small" onClick={() => decide(t.id, "rejected")}>رد</button></div>
          </> : t.reply && <div className="explain">{t.reply}</div>}
        </div>))}
  </>;
}

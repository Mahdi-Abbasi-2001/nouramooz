"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, StateBlock, useLoad } from "@/components/ui";
import { faDate } from "@/lib/format";

const STATUS: Record<string, [string, string]> = { open: ["در انتظار بررسی", ""], done: ["انجام شد", "ok"], rejected: ["رد شد", "no"] };

export default function Tickets() {
  const { data, error, reload } = useLoad<any[]>(() => api("/tickets/mine"), []);
  const [form, setForm] = useState({ course_name: "", message: "" });
  const [msg, setMsg] = useState("");
  async function send(e: React.FormEvent) {
    e.preventDefault(); setMsg("");
    try { await api("/tickets", { body: form }); setForm({ course_name: "", message: "" }); setMsg("درخواست ثبت شد."); reload(); }
    catch (err: any) { setMsg(err.message === "offline" ? "اینترنت وصل نیست." : err.message); }
  }
  return (
    <main className="narrow">
      <div className="stack">
        <h1>درخواست‌ها</h1>
        <p className="muted">نمونه سوال‌ها را فقط مدیر سامانه اضافه می‌کند. اگر درس یا ترمی کم است، این‌جا درخواست بده.</p>
        <form className="card" onSubmit={send}>
          <input value={form.course_name} onChange={e => setForm({ ...form, course_name: e.target.value })} placeholder="نام یا کد درس" aria-label="نام یا کد درس" required minLength={2} />
          <textarea rows={3} value={form.message} onChange={e => setForm({ ...form, message: e.target.value })} placeholder="توضیح: کدام ترم‌ها؟" aria-label="توضیح" />
          <button className="btn">ثبت درخواست</button>
          {msg && <span className="muted" role="status">{msg}</span>}
        </form>
        {error ? <ErrorState error={error} retry={reload} /> : !data ? <Loading /> : data.length === 0 ? <StateBlock icon="+" title="هنوز درخواستی نداده‌ای" /> :
          data.map(t => { const [label, tone] = STATUS[t.status]; return (
            <div className="card" key={t.id}>
              <div className="row"><b>{t.course_name}</b><span className={`pill ${tone}`}>{label}</span></div>
              {t.message && <span>{t.message}</span>}
              {t.reply && <div className="explain">پاسخ مدیر: {t.reply}</div>}
              <span className="muted">{faDate(t.created_at)}</span>
            </div>); })}
      </div>
    </main>
  );
}

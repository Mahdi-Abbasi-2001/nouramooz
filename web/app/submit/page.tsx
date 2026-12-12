"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { StateBlock, useLoad } from "@/components/ui";

export default function Submit() {
  const courses = useLoad<any[]>(() => api("/courses"), []);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function send(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    if (!form.get("course_id")) form.delete("course_id");
    setBusy(true); setError("");
    try { await api("/papers/submit", { form }); setDone(true); }
    catch (err: any) { setError(err.message === "offline" ? "اینترنت وصل نیست." : err.message); }
    setBusy(false);
  }
  if (done) return (
    <main className="narrow"><StateBlock icon="✓" title="دریافت شد">
      <p className="muted">نمونه سوال در صف بررسی است.</p>
      <a className="btn" href="/">بازگشت به درس‌ها</a><button className="btn ghost" onClick={() => setDone(false)}>ارسال یکی دیگر</button>
    </StateBlock></main>
  );
  return (
    <main className="narrow">
      <form className="stack" onSubmit={send}>
        <h1>ارسال نمونه سوال</h1>
        <p className="muted">بعد از تأیید، به بانک سؤال همه اضافه می‌شود.</p>
        <label className="card" style={{ borderStyle: "dashed" }}><b>عکس یا PDF را انتخاب کن</b><input type="file" name="file" accept=".pdf,.png,.jpg,.jpeg" required /></label>
        <select name="course_id" aria-label="درس" defaultValue=""><option value="">درس: نمی‌دانم</option>{courses.data?.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select>
        <input name="term" aria-label="ترم" placeholder="ترم (مثلاً 14031)" inputMode="numeric" />
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn" disabled={busy}>{busy ? "در حال ارسال…" : "ارسال"}</button>
      </form>
    </main>
  );
}

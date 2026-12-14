"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { applyPrefs, useLoad } from "@/components/ui";
import { Pack, removePack, savePack, savedPacks } from "@/lib/offline";
import { fa, faDate } from "@/lib/format";

function Display() {
  const [prefs, setPrefs] = useState({ mode: false, text: false, lite: false });
  useEffect(() => { setPrefs({ mode: localStorage.getItem("mode") === "dark", text: !!localStorage.getItem("text"), lite: !!localStorage.getItem("lite") }); }, []);
  const box = (key: "mode" | "text" | "lite", on: string, label: string) => (
    <label className="row" style={{ justifyContent: "flex-start" }}>
      <input type="checkbox" style={{ width: "auto" }} checked={prefs[key]} onChange={e => {
        if (e.target.checked) localStorage.setItem(key, on); else localStorage.removeItem(key);
        setPrefs({ ...prefs, [key]: e.target.checked }); applyPrefs();
      }} />{label}</label>);
  return <section className="card"><h2>نمایش</h2>{box("mode", "dark", "حالت تیره")}{box("text", "large", "متن بزرگ‌تر")}{box("lite", "1", "حالت کم‌مصرف (قلم ساده، بدون به‌روزرسانی خودکار گفت‌وگو)")}</section>;
}

function OfflineCourses() {
  const { data } = useLoad<any[]>(() => api("/courses"), []);
  const [packs, setPacks] = useState<Pack[]>([]);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(0);
  useEffect(() => { setPacks(savedPacks()); }, []);
  async function save(id: number) {
    setMsg(""); setBusy(id);
    try { await savePack(id); setPacks(savedPacks()); setMsg("ذخیره شد"); }
    catch (e: any) { setMsg(/exam first/.test(e.message) ? "اول آزمونت را تمام کن." : e.name === "QuotaExceededError" ? "حافظه مرورگر کافی نیست." : e.message); }
    setBusy(0);
  }
  return (
    <section className="card">
      <h2>مطالعه بدون اینترنت</h2>
      <span className="muted">درس‌نامه‌ها و سؤال‌ها روی همین دستگاه ذخیره می‌شوند و با خروج از حساب پاک می‌شوند.</span>
      {data?.filter(c => c.enrolled).map(c => {
        const saved = packs.find(p => p.id === c.id);
        return <div className="plan-item" key={c.id}>
          <div className="row"><span>{c.title}</span>
            <button className="btn ghost small" disabled={busy === c.id} onClick={() => save(c.id)}>{saved ? "به‌روزرسانی" : "ذخیره"}</button></div>
          {saved && <div className="row"><span className="muted">{fa(saved.questions.length)} سؤال · {faDate(saved.saved)}</span>
            <button className="linkbtn" onClick={() => { removePack(c.id); setPacks(savedPacks()); }}>حذف</button></div>}
        </div>;
      })}
      {packs.length > 0 && <a className="btn small" href="/offline">باز کردن</a>}
      {msg && <span className="muted" role="status">{msg}</span>}
    </section>
  );
}

function SendFeedback() {
  const [text, setText] = useState("");
  const [msg, setMsg] = useState("");
  async function send(e: React.FormEvent) {
    e.preventDefault(); setMsg("");
    try { await api("/feedback", { body: { text, page: document.referrer.slice(-100) } }); setText(""); setMsg("رسید. ممنون!"); }
    catch (err: any) { setMsg(err.message); }
  }
  return (
    <form className="card" onSubmit={send}>
      <h2>نظرت درباره نورآموز</h2>
      <textarea rows={4} value={text} onChange={e => setText(e.target.value)} placeholder="چه چیزی خوب است؟ چه چیزی آزارت می‌دهد؟" aria-label="بازخورد" required minLength={5} maxLength={2000} />
      <div><button className="btn small">ارسال</button></div>
      {msg && <span className="muted" role="status">{msg}</span>}
    </form>
  );
}

export default function Settings() {
  return <main className="narrow"><div className="stack"><h1>تنظیمات</h1><Display /><OfflineCourses /><SendFeedback /></div></main>;
}

"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useLoad } from "@/components/ui";
import { fa } from "@/lib/format";

function Settings() {
  const { data, reload } = useLoad(() => api("/me/reminders"), []);
  const [msg, setMsg] = useState("");
  if (!data) return null;
  const { linked, ...prefs } = data;
  async function save(patch: object) {
    setMsg("");
    try { await api("/me/reminders", { method: "PUT", body: { ...prefs, ...patch } }); await reload(); setMsg("ذخیره شد"); } catch (e: any) { setMsg(e.message); }
  }
  const check = (key: "daily" | "classes" | "replies" | "groups", label: string) => (
    <label className="row" style={{ justifyContent: "flex-start" }}><input type="checkbox" style={{ width: "auto" }} checked={prefs[key]} onChange={e => save({ [key]: e.target.checked })} />{label}</label>
  );
  return (
    <div className="card">
      <b>یادآوری‌ها</b>
      <span className="muted">{linked ? "حساب «بله» وصل است." : "هنوز حساب «بله» را وصل نکرده‌ای؛ تا وصل نشود پیامی نمی‌رسد."}</span>
      {check("daily", "یادآوری روزانه مرور و امتحان")}
      {(prefs.daily || prefs.groups) && <label className="row" style={{ justifyContent: "flex-start" }}>ساعت (به وقت تهران)
        <select value={prefs.hour} onChange={e => save({ hour: Number(e.target.value) })} style={{ width: "auto" }}>{Array.from({ length: 14 }, (_, i) => i + 8).map(h => <option key={h} value={h}>{fa(h)}</option>)}</select></label>}
      {check("classes", "کلاس‌ها: تکلیف‌ها و اطلاعیه‌ها (برای استاد: خلاصه جمعه‌ها)")}
      {check("replies", "جواب سؤال‌هایم")}
      {check("groups", "خلاصه روزانه پیام‌های گروه‌های مطالعه")}
      <span className="muted">بین ساعت ۲۲ تا ۸ پیامی فرستاده نمی‌شود. در ربات هم با <bdi dir="ltr">/stop</bdi> خاموش می‌شوند.</span>
      {linked && <button className="linkbtn" onClick={async () => { await api("/me/bale", { method: "DELETE" }); reload(); }}>قطع اتصال «بله»</button>}
      {msg && <span className="muted" role="status">{msg}</span>}
    </div>
  );
}

export default function Bale() {
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState("");
  async function getCode() {
    try { setCode((await api("/auth/bale-link-code", { method: "POST" })).code); } catch (e: any) { setMsg(e.message); }
  }
  const command = `/start ${code}`;
  async function copy() {
    try { await navigator.clipboard.writeText(command); setMsg("کپی شد"); } catch { setMsg("متن را دستی کپی کن"); }
  }
  return (
    <main className="narrow">
      <div className="stack">
        <h1>اتصال به «بله»</h1>
        <div className="card" style={{ alignItems: "center", textAlign: "center" }}>
          {!code ? <button className="btn" onClick={getCode}>دریافت کد اتصال</button> : <>
            <span className="muted">این متن را برای ربات نورآموز بفرست</span>
            <h1 dir="ltr">{command}</h1>
            <button className="btn ghost" onClick={copy}>کپی</button>
          </>}
          {msg && <span className="muted" role="status">{msg}</span>}
        </div>
        <Settings />
        <div className="card"><b>در ربات می‌توانی</b><span>مرور روزانه</span><span>آزمون سریع ۵ سؤالی</span></div>
      </div>
    </main>
  );
}

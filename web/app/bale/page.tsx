"use client";
import { useState } from "react";
import { api } from "@/lib/api";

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
        <div className="card"><b>در ربات می‌توانی</b><span>مرور روزانه</span><span>آزمون سریع ۵ سؤالی</span><span>ارسال عکس نمونه سوال</span></div>
      </div>
    </main>
  );
}

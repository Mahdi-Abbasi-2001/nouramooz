"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, StateBlock, useLoad } from "@/components/ui";

export default function Teachers() {
  const load = useLoad<any[]>(() => api("/admin/teachers"), []);
  const [form, setForm] = useState({ phone: "", name: "" });
  const [msg, setMsg] = useState("");
  async function run(fn: () => Promise<unknown>, ok: string) {
    setMsg("");
    try { await fn(); setMsg(ok); load.reload(); } catch (e: any) { setMsg(e.message); }
  }
  return <>
    <form className="card" onSubmit={e => { e.preventDefault(); run(() => api(`/admin/teachers?${new URLSearchParams(form)}`, { method: "POST" }), "استاد اضافه شد"); setForm({ phone: "", name: "" }); }}>
      <div className="row inline">
        <input value={form.phone} onChange={e => setForm({ ...form, phone: e.target.value })} placeholder="شماره موبایل" aria-label="شماره موبایل" dir="ltr" required />
        <input value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} placeholder="نام استاد" aria-label="نام" />
        <button className="btn">افزودن استاد</button>
      </div>
    </form>
    {msg && <p role="status"><b>{msg}</b></p>}
    {load.error ? <ErrorState error={load.error} retry={load.reload} /> : !load.data ? <Loading /> : load.data.length === 0 ? <StateBlock icon="?" title="هنوز استادی اضافه نشده" /> :
      <div className="card table"><table><thead><tr><th>نام</th><th>شماره</th><th></th></tr></thead><tbody>
        {load.data.map(t => <tr key={t.id}><td>{t.name || "—"}</td><td><bdi>{t.phone}</bdi></td><td><button className="btn ghost small" onClick={() => run(() => api(`/admin/teachers/${t.id}`, { method: "DELETE" }), "حذف شد")}>برداشتن نقش استاد</button></td></tr>)}
      </tbody></table></div>}
  </>;
}

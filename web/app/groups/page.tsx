"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, StateBlock, useLoad } from "@/components/ui";
import { nameFirst } from "@/components/notes";
import { fa } from "@/lib/format";

export default function Groups() {
  const { data, error, reload } = useLoad(async () => ({ ...(await api("/groups")), courses: await api("/courses") }), []);
  const [form, setForm] = useState({ name: "", course_id: "", about: "", private: false });
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState("");
  if (error) return <main><ErrorState error={error} retry={reload} /></main>;
  if (!data) return <main><Loading /></main>;
  async function go(fn: () => Promise<{ id: number }>) {
    setMsg("");
    try { location.href = `/groups/${(await fn()).id}`; } catch (e: any) { setMsg(nameFirst(e.message)); }
  }
  const enrolled = new Set(data.courses.filter((c: any) => c.enrolled).map((c: any) => c.id));
  const open = [...data.open].sort((a: any, b: any) => Number(enrolled.has(b.course_id)) - Number(enrolled.has(a.course_id)));
  const card = (g: any, action: React.ReactNode) => (
    <div className="plan-item" key={g.id}>
      <div className="row"><b><bdi>{g.name}</bdi></b>{action}</div>
      <span className="muted">{g.course} · {fa(g.members)} عضو{g.private ? " · خصوصی" : ""}{g.about ? ` · ${g.about}` : ""}</span>
    </div>);
  return (
    <main>
      <div className="stack">
        <h1>گروه‌های مطالعه</h1>
        {msg && <p className="error" role="alert">{msg}</p>}
        <div className="cols today">
          <div className="stack">
            <section className="card today-plan">
              <h2>گروه‌های من</h2>
              {data.mine.length === 0 ? <span className="muted">هنوز عضو گروهی نیستی.</span> : data.mine.map((g: any) => card(g, <a className="btn small" href={`/groups/${g.id}`}>ورود</a>))}
            </section>
            <section className="card">
              <h2>گروه‌های باز</h2>
              {open.length === 0 ? <span className="muted">گروه بازی نیست. اولی را تو بساز.</span> : open.map((g: any) => card(g, <button className="btn ghost small" disabled={g.full} onClick={() => go(() => api(`/groups/${g.id}/join`, { method: "POST" }))}>{g.full ? "پر است" : "پیوستن"}</button>))}
              <span className="muted">با پیوستن، اعضا نام تو و تعداد سؤال‌هایی که این هفته در همان درس جواب داده‌ای را می‌بینند.</span>
            </section>
          </div>
          <div className="stack">
            <form className="card" onSubmit={e => { e.preventDefault(); go(() => api("/groups/join", { body: { code } })); }}>
              <b>پیوستن با کد</b>
              <input value={code} onChange={e => setCode(e.target.value)} placeholder="کد گروه" aria-label="کد گروه" dir="ltr" required />
              <button className="btn small">پیوستن</button>
            </form>
            <form className="card" onSubmit={e => { e.preventDefault(); go(() => api("/groups", { body: { ...form, course_id: Number(form.course_id) } })); }}>
              <b>گروه جدید</b>
              <input value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} placeholder="نام گروه" aria-label="نام گروه" required minLength={3} />
              <select value={form.course_id} onChange={e => setForm({ ...form, course_id: e.target.value })} aria-label="درس" required>
                <option value="">درس…</option>{data.courses.map((c: any) => <option key={c.id} value={c.id}>{c.title}</option>)}</select>
              <input value={form.about} onChange={e => setForm({ ...form, about: e.target.value })} placeholder="هدف گروه (اختیاری)" aria-label="هدف گروه" maxLength={300} />
              <label className="row muted" style={{ justifyContent: "flex-start" }}><input type="checkbox" style={{ width: "auto" }} checked={form.private} onChange={e => setForm({ ...form, private: e.target.checked })} />خصوصی (فقط با کد)</label>
              <button className="btn">ساخت گروه</button>
            </form>
          </div>
        </div>
      </div>
    </main>
  );
}

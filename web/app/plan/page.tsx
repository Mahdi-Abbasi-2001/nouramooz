"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, Meter, StateBlock, useLoad } from "@/components/ui";
import { fa, faDate, pct } from "@/lib/format";

/** The whole term on one page: each exam's date, how ready the student is, and what to work on. */
export default function Plan() {
  const { data, error, reload } = useLoad(async () => {
    const courses = (await api("/courses")).filter((c: any) => c.enrolled);
    return Promise.all(courses.map(async (c: any) => ({ ...c, progress: await api(`/review/progress/${c.id}`) })));
  }, []);
  const [msg, setMsg] = useState("");
  if (error) return <main><ErrorState error={error} retry={reload} /></main>;
  if (!data) return <main><Loading /></main>;
  // nearest exam first; courses without a date last
  const rows = [...data].sort((a, b) => (a.progress.days_left ?? 1e9) - (b.progress.days_left ?? 1e9));
  async function save(id: number, value: string) {
    if (!value) return;
    setMsg("");
    try { await api(`/courses/${id}/enroll`, { body: { exam_date: new Date(value).toISOString() } }); setMsg("تاریخ امتحان ذخیره شد"); reload(); }
    catch (e: any) { setMsg(e.message); }
  }
  return (
    <main>
      <div className="stack">
        <h1>برنامه ترم</h1>
        {msg && <p role="status">{msg}</p>}
        {rows.length === 0 && <StateBlock icon="+" title="هنوز درسی نداری"><a className="btn" href="/dashboard">افزودن درس</a></StateBlock>}
        {rows.map(c => { const p = c.progress; const ready = p.readiness_on_exam_day ?? p.readiness_today; return (
          <section className="card" key={c.id}>
            <div className="row"><h2><a href={`/courses/${c.id}`}>{c.title}</a></h2>
              {p.days_left != null ? <span className={`pill ${p.days_left <= 7 ? "no" : ""}`}>{fa(p.days_left)} روز تا امتحان</span> : <span className="pill">بدون تاریخ</span>}</div>
            <div className="row"><span>{p.readiness_on_exam_day != null ? "آمادگی پیش‌بینی‌شده در روز امتحان" : "آمادگی امروز"}</span><b>{pct(ready)}</b></div>
            <Meter value={ready ?? 0} />
            {p.weak_topics.length > 0 && <span className="muted">تمرین لازم: {p.weak_topics.slice(0, 3).map((t: any) => t.topic).join("، ")}</span>}
            <label className="row muted" style={{ justifyContent: "flex-start" }}>تاریخ امتحان{c.exam_date ? `: ${faDate(c.exam_date)}` : ""}
              <input type="date" aria-label={`تاریخ امتحان ${c.title}`} style={{ width: "auto" }} onChange={e => save(c.id, e.target.value)} /></label>
          </section>); })}
      </div>
    </main>
  );
}

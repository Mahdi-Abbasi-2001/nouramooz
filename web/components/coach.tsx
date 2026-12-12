"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { openExam } from "@/lib/exam";
import { useLoad } from "@/components/ui";
import { fa } from "@/lib/format";

/** Today's plan for one course. Built by rules on the server, with a reason for every item. */
export function CoachCard({ courseId }: { courseId: number }) {
  const { data, error, reload } = useLoad(() => api(`/coach/today?course_id=${courseId}`), [courseId]);
  const [msg, setMsg] = useState("");
  if (error) return <section className="card"><b>برنامه امروز</b><span className="muted">برنامه بارگذاری نشد.</span><button className="btn ghost small" onClick={reload}>تلاش دوباره</button></section>;
  if (!data || data.items.length === 0) return null;

  async function act(fn: () => Promise<unknown>) {
    setMsg("");
    try { await fn(); } catch (e: any) { setMsg(e.message === "offline" ? "اینترنت وصل نیست." : e.message); }
  }
  const start = (item: any) => act(async () => {
    if (item.type === "review") location.href = `/review?course=${courseId}`;
    else openExam(await api(`/coach/today/${courseId}/${item.index}/start`, { method: "POST" }));
  });
  const set = (index: number, status: string) => act(async () => {
    await api(`/coach/today/${courseId}/${index}`, { body: { status } });
    await reload();
  });
  const left = data.items.filter((i: any) => i.status === "pending").length;

  return (
    <section className="card">
      <div className="row">
        <h2>برنامه امروز</h2>
        {data.cram && <span className="pill no">روزهای آخر</span>}
        <select aria-label="زمان مطالعه در روز" value={data.minutes} style={{ width: "auto", padding: "4px 10px" }}
          onChange={e => act(async () => { await api("/coach/settings", { method: "PUT", body: { minutes: Number(e.target.value) } }); await reload(); })}>
          {Array.from(new Set([10, 15, 30, 45, 60, data.minutes])).sort((a, b) => a - b).map(m => <option key={m} value={m}>{fa(m)} دقیقه</option>)}
        </select>
      </div>
      {left === 0 && <p className="muted">برنامه امروز تمام شد. آفرین!</p>}
      {data.items.map((item: any) => (
        <div className="plan-item" key={item.index}>
          <div className="row">
            <b>{item.type === "review" ? item.title : `تمرین: ${item.title}`}</b>
            <span className="muted">{fa(item.count)} {item.type === "review" ? "کارت" : "سؤال"}</span>
          </div>
          <details><summary className="muted">چرا؟</summary><p className="muted">{item.reason}</p></details>
          <div className="row">
            {item.status === "pending" ? <>
              <button className="btn small" onClick={() => start(item)}>شروع</button>
              <button className="linkbtn" onClick={() => set(item.index, "skipped")}>امروز نه</button>
            </> : <>
              <span className={`pill ${item.status === "done" ? "ok" : ""}`}>{item.status === "done" ? "انجام شد" : "رد شد"}</span>
              {item.status === "skipped" && <button className="linkbtn" onClick={() => set(item.index, "pending")}>برگرداندن</button>}
            </>}
          </div>
        </div>
      ))}
      {msg && <p className="error" role="alert">{msg}</p>}
    </section>
  );
}

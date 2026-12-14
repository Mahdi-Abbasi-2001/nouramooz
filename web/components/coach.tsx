"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { openExam } from "@/lib/exam";
import { useLoad } from "@/components/ui";
import { fa } from "@/lib/format";

function PlanItem({ item, course, onStart, onSet }: { item: any; course?: string; onStart: () => void; onSet: (status: string) => void }) {
  return (
    <div className="plan-item">
      <div className="row">
        <b>{item.type === "review" ? item.title : `تمرین: ${item.title}`}</b>
        <span className="muted">{course ? `${course} · ` : ""}{fa(item.count)} {item.type === "review" ? "کارت" : "سؤال"}</span>
      </div>
      <details><summary className="muted">چرا؟</summary><p className="muted">{item.reason}</p></details>
      <div className="row">
        {item.status === "pending" ? <>
          <button className="btn small" onClick={onStart}>شروع</button>
          <button className="linkbtn" onClick={() => onSet("skipped")}>امروز نه</button>
        </> : <>
          <span className={`pill ${item.status === "done" ? "ok" : ""}`}>{item.status === "done" ? "انجام شد" : "رد شد"}</span>
          {item.status === "skipped" && <button className="linkbtn" onClick={() => onSet("pending")}>برگرداندن</button>}
        </>}
      </div>
    </div>
  );
}

/** While the agent is deciding, look again every few seconds. */
function usePoll(on: boolean, reload: () => void) {
  useEffect(() => {
    if (!on) return;
    const t = setInterval(() => { if (!document.hidden) reload(); }, 3000);
    return () => clearInterval(t);
  }, [on, reload]);
}

/** Today's plans of all the student's courses in one list, for the dashboard. */
export function TodayPlan({ courses }: { courses: { id: number; title: string }[] }) {
  const ids = courses.map(c => c.id).join();
  const { data, error, reload } = useLoad(() => Promise.all(courses.map(async c => ({ course: c, plan: await api(`/coach/today?course_id=${c.id}`) }))), [ids]);
  const [msg, setMsg] = useState("");
  const thinking = !!data?.some(d => d.plan.thinking);
  usePoll(thinking, reload);
  async function act(fn: () => Promise<unknown>) {
    setMsg("");
    try { await fn(); } catch (e: any) { setMsg(e.message === "offline" ? "اینترنت وصل نیست." : e.message); }
  }
  const coach = data?.[0]?.plan.agent;
  const rows = data?.flatMap(({ course, plan }) => plan.items.map((item: any) => ({ course, item }))) ?? [];
  // reviews first: those are the questions about to be forgotten
  rows.sort((a, b) => Number(b.item.type === "review") - Number(a.item.type === "review"));
  const minutes = data?.[0]?.plan.minutes;
  return (
    <section className="card today-plan">
      <div className="row">
        <h2>امروز این‌ها را بخوان</h2>
        {minutes && <select aria-label="زمان مطالعه برای هر درس" value={minutes} style={{ width: "auto", padding: "4px 10px" }}
          onChange={e => act(async () => { await api("/coach/settings", { method: "PUT", body: { minutes: Number(e.target.value) } }); await reload(); })}>
          {Array.from(new Set([10, 15, 30, 45, 60, minutes])).sort((a, b) => a - b).map(m => <option key={m} value={m}>{fa(m)} دقیقه برای هر درس</option>)}
        </select>}
      </div>
      {error ? <button className="btn ghost small" onClick={reload}>برنامه بارگذاری نشد؛ تلاش دوباره</button>
        : !data ? <span className="muted">در حال آماده کردن برنامه…</span>
        : courses.length === 0 ? <span className="muted">یک درس اضافه کن تا برنامه‌ات ساخته شود.</span>
        : rows.length === 0 ? <span className="muted">هنوز سؤالی برای برنامه‌ریزی نیست.</span> : null}
      {coach?.available && <label className="row muted" style={{ justifyContent: "flex-start" }}>
        <input type="checkbox" style={{ width: "auto" }} checked={coach.on}
          onChange={e => act(async () => { await api("/coach/settings", { method: "PUT", body: { agent: e.target.checked } }); await reload(); })} />
        مربی هوشمند: برنامه را با نگاه به پیشرفت من بچیند
      </label>}
      {thinking && <span className="muted" role="status">مربی دارد برنامه امروز را بررسی می‌کند…</span>}
      {data?.filter(d => d.plan.note).map(d => <p className="explain" style={{ margin: 0 }} key={d.course.id}><b>{d.course.title}: </b><bdi>{d.plan.note}</bdi></p>)}
      {rows.map(({ course, item }) => <PlanItem key={`${course.id}-${item.index}`} item={item} course={course.title}
        onStart={() => act(async () => {
          if (item.type === "review") location.href = `/review?course=${course.id}`;
          else openExam(await api(`/coach/today/${course.id}/${item.index}/start`, { method: "POST" }));
        })}
        onSet={status => act(async () => { await api(`/coach/today/${course.id}/${item.index}`, { body: { status } }); await reload(); })} />)}
      {msg && <p className="error" role="alert">{msg}</p>}
    </section>
  );
}

/** Today's plan for one course. Built by rules, or by the coach agent if the student switched it on. */
export function CoachCard({ courseId }: { courseId: number }) {
  const { data, error, reload } = useLoad(() => api(`/coach/today?course_id=${courseId}`), [courseId]);
  const [msg, setMsg] = useState("");
  usePoll(!!data?.thinking, reload);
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
      {data.thinking && <span className="muted" role="status">مربی دارد برنامه امروز را بررسی می‌کند…</span>}
      {data.note && <p className="explain" style={{ margin: 0 }}><bdi>{data.note}</bdi></p>}
      {left === 0 && <p className="muted">برنامه امروز تمام شد. آفرین!</p>}
      {data.items.map((item: any) => <PlanItem key={item.index} item={item} onStart={() => start(item)} onSet={status => set(item.index, status)} />)}
      {msg && <p className="error" role="alert">{msg}</p>}
    </section>
  );
}

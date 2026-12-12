"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, Meter, StateBlock, useLoad } from "@/components/ui";
import { fa, faDate, pct, utc } from "@/lib/format";
import { ClassAssignments } from "@/components/assignments";
import { ClassCommunity } from "@/components/community";

const KIND: Record<string, string> = { mock: "آزمون شبیه‌سازی", quick: "آزمون سریع", practice: "تمرین", assignment: "تکلیف" };

function StudentPanel({ classId, studentId, onRemoved }: { classId: number; studentId: number; onRemoved: () => void }) {
  const { data, error, reload } = useLoad(() => api(`/teacher/classes/${classId}/students/${studentId}`), [classId, studentId]);
  const [confirm, setConfirm] = useState(false);
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  async function remove() {
    if (!confirm) { setConfirm(true); return; }
    await api(`/teacher/classes/${classId}/students/${studentId}`, { method: "DELETE" });
    onRemoved();
  }
  return (
    <section className="card">
      <div className="row"><h2>{data.name}</h2><button className="btn ghost small" onClick={remove}>{confirm ? "مطمئنی؟ دوباره بزن" : "حذف از کلاس"}</button></div>
      <b>مباحث (ضعیف‌ترین اول)</b>
      {data.topics.length === 0 ? <span className="muted">داده‌ای نیست.</span> :
        data.topics.map((t: any) => <div key={t.topic}><div className="row"><span>{t.topic}</span><span className="muted">{pct(t.accuracy)} از {fa(t.answered)} پاسخ</span></div><Meter value={t.accuracy} /></div>)}
      <b>آزمون‌ها</b>
      {data.exams.length === 0 ? <span className="muted">هنوز آزمونی نداده است.</span> :
        <div className="table"><table><thead><tr><th>نوع</th><th>سؤال</th><th>نمره</th><th>تاریخ</th></tr></thead><tbody>
          {data.exams.map((e: any, i: number) => <tr key={i}><td>{KIND[e.kind]}</td><td>{fa(e.questions)}</td><td>{fa(Math.round(e.score))}٪</td><td>{faDate(e.finished_at)}</td></tr>)}
        </tbody></table></div>}
    </section>
  );
}

const QUIET_DAYS = 7;
const LOW_READINESS = 0.4;

/** Why a student needs a look, or null. */
function concern(s: any): string | null {
  if (!s.last_active) return "هنوز تمرین نکرده";
  const days = Math.floor((Date.now() - utc(s.last_active).getTime()) / 86400000);
  if (days >= QUIET_DAYS) return `${fa(days)} روز است فعالیتی ندارد`;
  if (s.readiness != null && s.readiness < LOW_READINESS) return `آمادگی پایین: ${pct(s.readiness)}`;
  return null;
}

function ClassView({ room, onChanged }: { room: any; onChanged: () => void }) {
  const students = useLoad<any[]>(() => api(`/teacher/classes/${room.id}/students`), [room.id]);
  const weak = useLoad<any[]>(() => api(`/teacher/classes/${room.id}/weak-topics`), [room.id]);
  const [selected, setSelected] = useState<number | null>(null);
  if (students.error) return <ErrorState error={students.error} retry={students.reload} />;
  const data = students.data;
  if (!data) return <Loading />;
  const flagged = data.map(s => ({ ...s, why: concern(s) })).filter(s => s.why);
  return (
    <>
      <section className="card today-plan">
        <div className="row"><h2>{room.title} <span className="muted">{room.course}</span></h2><span className="pill">کد کلاس: <bdi>{room.code}</bdi></span></div>
        {data.length === 0 ? <span className="muted">هنوز دانشجویی نپیوسته است. کد کلاس را به دانشجویان بده.</span>
          : flagged.length === 0 ? <span className="muted">همه این هفته فعال بوده‌اند.</span>
          : <><b>به این‌ها سر بزن</b>{flagged.map(s => (
              <div className="plan-item" key={s.id}><div className="row"><span><b>{s.name}</b> <span className="muted">{s.why}</span></span>
                <button className="btn ghost small" onClick={() => setSelected(s.id)}>جزئیات</button></div></div>))}</>}
      </section>

      {data.length > 0 && <section className="card table">
        <h2>دانشجویان</h2>
        <table><thead><tr><th>دانشجو</th><th>آخرین فعالیت</th><th>آزمون</th><th>میانگین</th><th>دقت</th><th>آمادگی</th></tr></thead><tbody>
          {data.map(s => (
            <tr key={s.id} style={{ background: selected === s.id ? "var(--soft)" : undefined }}>
              <td><button className="linkbtn" onClick={() => setSelected(s.id)}><b>{s.name}</b></button><div className="muted"><bdi>{s.phone}</bdi></div></td>
              <td>{s.last_active ? faDate(s.last_active) : "—"}</td><td>{fa(s.exams_finished)}</td>
              <td>{s.average_score == null ? "—" : `${fa(Math.round(s.average_score))}٪`}</td><td>{pct(s.accuracy)}</td><td>{pct(s.readiness)}</td>
            </tr>))}
        </tbody></table>
      </section>}
      {selected && <StudentPanel key={selected} classId={room.id} studentId={selected} onRemoved={() => { setSelected(null); students.reload(); weak.reload(); onChanged(); }} />}

      {weak.data && weak.data.length > 0 && <section className="card">
        <h2>ضعیف‌ترین مباحث کلاس</h2>
        {weak.data.map(t => <div key={t.topic}><div className="row"><span>{t.topic}</span><span className="muted">{pct(t.accuracy)} درست از {fa(t.answered)} پاسخ</span></div><Meter value={t.accuracy} /></div>)}
      </section>}

      <ClassCommunity key={`c-${room.id}`} classId={room.id} />
      <ClassAssignments key={`a-${room.id}`} classId={room.id} courseId={room.course_id} />
    </>
  );
}

export default function Teacher() {
  const { data, error, reload } = useLoad(async () => ({ classes: await api("/teacher/classes"), courses: await api("/courses") }), []);
  const [current, setCurrent] = useState<number | null>(null);
  const [form, setForm] = useState({ title: "", course_id: "" });
  const [msg, setMsg] = useState("");
  if (error) return <main>{/teachers only/i.test(error) ? <StateBlock icon="!" title="این بخش فقط برای اساتید است" /> : <ErrorState error={error} retry={reload} />}</main>;
  if (!data) return <main><Loading /></main>;
  const room = data.classes.find((c: any) => c.id === current) || data.classes[0];
  async function create(e: React.FormEvent) {
    e.preventDefault(); setMsg("");
    try { const r = await api("/teacher/classes", { body: { title: form.title, course_id: Number(form.course_id) } }); setForm({ title: "", course_id: "" }); setCurrent(r.id); await reload(); }
    catch (err: any) { setMsg(err.message); }
  }
  return (
    <main>
      <div className="stack">
        <h1>داشبورد استاد</h1>
        <div className="cols today side-first">
          <div className="stack">
            {room ? <ClassView key={room.id} room={room} onChanged={reload} /> : <StateBlock icon="+" title="اولین کلاس را بساز" />}
          </div>
          <div className="stack">
            {data.classes.length > 0 && <section className="card">
              <h2>کلاس‌های من</h2>
              <div className="chips">{data.classes.map((c: any) => <button key={c.id} className={room?.id === c.id ? "on" : ""} onClick={() => setCurrent(c.id)}>{c.title} ({fa(c.students)})</button>)}</div>
            </section>}
            <form className="card" onSubmit={create}>
              <b>کلاس جدید</b>
              <input value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} placeholder="نام کلاس" aria-label="نام کلاس" required />
              <select value={form.course_id} onChange={e => setForm({ ...form, course_id: e.target.value })} aria-label="درس" required>
                <option value="">درس…</option>{data.courses.map((c: any) => <option key={c.id} value={c.id}>{c.title}</option>)}</select>
              <button className="btn">ساخت کلاس</button>
              {msg && <span className="error">{msg}</span>}
            </form>
          </div>
        </div>
      </div>
    </main>
  );
}

"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, Ring, StateBlock, useLoad } from "@/components/ui";
import { fa, faDate } from "@/lib/format";
import { MyAssignments } from "@/components/assignments";

const KIND: Record<string, string> = { mock: "آزمون شبیه‌سازی", quick: "آزمون سریع", practice: "تمرین", assignment: "تکلیف" };

export default function Dashboard() {
  const { data, error, reload } = useLoad(async () => ({ me: await api("/me/overview"), courses: await api("/courses") }), []);
  const [name, setName] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState("");
  if (error) return <main><ErrorState error={error} retry={reload} /></main>;
  if (!data) return <main><Loading /></main>;
  const { me, courses } = data;
  const others = courses.filter((c: any) => !c.enrolled);

  async function run(fn: () => Promise<unknown>, ok = "") {
    setMsg("");
    try { await fn(); setMsg(ok); await reload(); } catch (e: any) { setMsg(e.message); }
  }
  return (
    <main>
      <div className="stack">
        <h1>{me.nickname ? `سلام ${me.nickname}` : "سلام!"}</h1>
        {msg && <p role="status">{msg}</p>}
        {(!me.nickname || name !== null) && (
          <form className="card" onSubmit={e => { e.preventDefault(); run(() => api("/me", { method: "PATCH", body: { nickname: name } }), "ذخیره شد"); setName(null); }}>
            <b>نام تو</b>
            <div className="row inline"><input value={name ?? ""} onChange={e => setName(e.target.value)} aria-label="نام" placeholder="مثلاً سارا احمدی" required minLength={2} /><button className="btn small">ذخیره</button></div>
          </form>
        )}

        <MyAssignments />

        {me.courses.length === 0 && <p className="muted">هنوز درسی نداری. از فهرست پایین اضافه کن.</p>}
        <div className="grid3">
          {me.courses.map((c: any) => (
            <div className="card" key={c.id}>
              <div className="row"><h2>{c.title}</h2>{c.days_left != null && <span className="pill">{fa(c.days_left)} روز</span>}</div>
              <div className="row" style={{ flexWrap: "nowrap" }}><Ring value={c.readiness} />
                <div><div className="muted">آمادگی امروز</div><div className="muted">{fa(c.due_cards)} کارت برای مرور</div></div></div>
              <a className="btn" href={`/courses/${c.id}`}>ادامه</a>
            </div>))}
        </div>

        <div className="cols">
          <section className="card">
            <b>آزمون‌های اخیر</b>
            {me.recent_exams.length === 0 ? <StateBlock icon="?" title="هنوز آزمونی نداده‌ای" /> :
              <div className="table"><table><thead><tr><th>درس</th><th>نوع</th><th>نمره</th><th>تاریخ</th></tr></thead><tbody>
                {me.recent_exams.map((e: any, i: number) => <tr key={i}><td>{e.course}</td><td>{KIND[e.kind]}</td><td>{fa(Math.round(e.score))}٪</td><td>{faDate(e.finished_at)}</td></tr>)}
              </tbody></table></div>}
          </section>
          <section className="card">
            <b>کلاس‌های من</b>
            {me.classes.map((c: any) => <div className="row" key={c.id}><span>{c.title} <span className="muted">({c.course})</span></span>
              <button className="linkbtn" onClick={() => run(() => api(`/me/classes/${c.id}`, { method: "DELETE" }), "از کلاس خارج شدی")}>خروج</button></div>)}
            <form className="row inline" onSubmit={e => { e.preventDefault(); run(() => api("/me/classes", { body: { code } }), "به کلاس پیوستی"); setCode(""); }}>
              <input value={code} onChange={e => setCode(e.target.value)} placeholder="کد کلاس" aria-label="کد کلاس" dir="ltr" required /><button className="btn small">پیوستن</button>
            </form>
            <span className="muted">با پیوستن، استاد نام و فعالیت تو را فقط در درس همان کلاس می‌بیند.</span>
            {me.nickname && <button className="linkbtn" onClick={() => setName(me.nickname)}>تغییر نام</button>}
          </section>
        </div>

        {others.length > 0 && <>
          <p className="muted">درس‌های دیگر</p>
          <div className="grid3">{others.map((c: any) => <div className="card" key={c.id}><b>{c.title}</b><div className="row"><span className="muted">{fa(c.question_count)} سؤال</span>
            <button className="btn ghost small" onClick={() => run(() => api(`/courses/${c.id}/enroll`, { body: {} }))}>افزودن به درس‌های من</button></div></div>)}</div>
        </>}
      </div>
    </main>
  );
}

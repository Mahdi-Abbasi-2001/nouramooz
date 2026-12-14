"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, Ring, useLoad } from "@/components/ui";
import { fa, faDate } from "@/lib/format";
import { MyAssignments } from "@/components/assignments";
import { TodayPlan } from "@/components/coach";
import { MyAnnouncements } from "@/components/community";
import { startExam } from "@/lib/exam";
import { Streak } from "@/components/motivation";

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
        <div className="row"><h1>{me.nickname ? `سلام ${me.nickname}` : "سلام!"}</h1><Streak streak={me.streak} /></div>
        {msg && <p role="status">{msg}</p>}
        {(!me.nickname || name !== null) && (
          <form className="card" onSubmit={e => { e.preventDefault(); run(() => api("/me", { method: "PATCH", body: { nickname: name } }), "ذخیره شد"); setName(null); }}>
            <b>نام تو</b>
            <div className="row inline"><input value={name ?? ""} onChange={e => setName(e.target.value)} aria-label="نام" placeholder="مثلاً سارا احمدی" required minLength={2} /><button className="btn small">ذخیره</button></div>
          </form>
        )}

        <div className="cols today">
          <div className="stack">
            <MyAnnouncements />
            <MyAssignments />
            <TodayPlan courses={me.courses} />
            {me.courses.some((c: any) => c.top_topics.length > 0) && (
              <section className="card">
                <h2>پرتکرارترین مباحث</h2>
                {me.courses.filter((c: any) => c.top_topics.length > 0).map((c: any) => (
                  <div className="plan-item" key={c.id}>
                    <b>{c.title}</b>
                    {c.top_topics.map((t: any) => (
                      <div className="row" key={t.id}>
                        <span><a href={`/topics/${t.id}`}>{t.title}</a> <span className="muted">در {fa(t.terms)} از {fa(c.term_count)} ترم</span></span>
                        <button className="btn ghost small" onClick={() => run(() => startExam(c.id, "practice", { topic_id: t.id }))}>تمرین</button>
                      </div>))}
                  </div>))}
              </section>)}
          </div>
          <div className="stack">
          <section className="card">
            <h2>آمادگی من</h2>
            {me.courses.map((c: any) => (
              <div className="plan-item" key={c.id}>
                <div className="row" style={{ flexWrap: "nowrap" }}>
                  <div><a href={`/courses/${c.id}`}><b>{c.title}</b></a>
                    <div className="muted">{c.readiness == null ? "یک آزمون بده تا حساب شود" : c.due_cards > 0 ? <a href={`/review?course=${c.id}`}>{fa(c.due_cards)} کارت برای مرور ←</a> : "کارتی برای مرور نیست"}</div>
                    {c.days_left != null && <span className="pill">{fa(c.days_left)} روز تا امتحان</span>}</div>
                  <Ring value={c.readiness} />
                </div>
                <a className="btn ghost small" href={`/courses/${c.id}`}>صفحه درس</a>
              </div>))}
            {others.length > 0 && <div className="plan-item">
              <span className="muted">افزودن درس</span>
              {others.map((c: any) => <div className="row" key={c.id}><span>{c.title} <span className="muted">{fa(c.question_count)} سؤال</span></span>
                <button className="btn ghost small" onClick={() => run(() => api(`/courses/${c.id}/enroll`, { body: {} }))}>افزودن</button></div>)}
            </div>}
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
          <section className="card">
            <b>آزمون‌های اخیر</b>
            {me.recent_exams.length === 0 ? <span className="muted">هنوز آزمونی نداده‌ای</span> :
              me.recent_exams.slice(0, 5).map((e: any, i: number) => (
                <div className="plan-item" key={i}>
                  <div className="row"><span>{e.course}</span><span className="pill">{fa(Math.round(e.score))}٪</span></div>
                  <span className="muted">{KIND[e.kind]} · {faDate(e.finished_at)}</span>
                </div>))}
          </section>
          </div>
        </div>
      </div>
    </main>
  );
}

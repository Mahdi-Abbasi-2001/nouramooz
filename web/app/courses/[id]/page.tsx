"use client";
import { use, useState } from "react";
import { api } from "@/lib/api";
import { startExam } from "@/lib/exam";
import { ErrorState, Heatmap, Loading, Meter, Ring, StateBlock, useLoad } from "@/components/ui";
import { fa, faDate, pct } from "@/lib/format";
import { CoachCard } from "@/components/coach";
import { Leaderboard, ShareCard } from "@/components/motivation";

export default function CoursePage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number(use(params).id);
  const [msg, setMsg] = useState("");
  const [date, setDate] = useState("");
  const { data, error, reload } = useLoad(async () => {
    const [courses, map, progress] = await Promise.all([api("/courses"), api(`/courses/${id}/topic-map`), api(`/review/progress/${id}`)]);
    return { course: courses.find((c: any) => c.id === id), map, progress };
  }, [id]);
  if (error) return <main><ErrorState error={error} retry={reload} /></main>;
  if (!data) return <main><Loading /></main>;
  const { course, map, progress } = data;

  async function start(kind: "mock" | "quick" | "practice", extra: object = {}) {
    setMsg("");
    try { await startExam(id, kind, extra); } catch (e: any) { setMsg(e.message); }
  }
  async function saveDate(e: React.FormEvent) {
    e.preventDefault();
    try { await api(`/courses/${id}/enroll`, { body: { exam_date: new Date(date).toISOString() } }); setMsg("تاریخ امتحان ذخیره شد"); reload(); }
    catch (err: any) { setMsg(err.message); }
  }
  const forecast = progress.readiness_on_exam_day ?? progress.readiness_today;

  if (map.total_questions === 0) return (
    <main>
      <h1>{course?.title}</h1>
      <StateBlock icon="?" title="هنوز سؤالی نیست">
        <p className="muted">برای این درس هنوز نمونه سوال تأییدشده‌ای نداریم.</p>
        <a className="btn" href="/tickets">درخواست افزودن نمونه سوال</a><a className="btn ghost" href="/dashboard">بازگشت به درس‌ها</a>
      </StateBlock>
    </main>
  );
  return (
    <main>
      <div className="stack">
        <div className="row"><h1>{course?.title}</h1>{progress.days_left != null && <span className="pill">{fa(progress.days_left)} روز تا امتحان</span>}</div>
        {msg && <p role="status">{msg}</p>}
        <CoachCard courseId={id} />
        <div className="cols">
          <div className="stack">
            <section className="card">
              <div className="row"><h2>مباحث پرتکرار</h2><span className="pill">تکرار {pct(map.repetition_rate)}</span></div>
              <p className="muted">هر دایره یک ترم است و عدد داخل آن، تعداد سؤال‌هاست. برای درس و تمرین، نام مبحث را بزن.</p>
              <Heatmap map={map} onTopic={topicId => { location.href = `/topics/${topicId}`; }} />
              <button className="btn ghost" onClick={() => start("practice", { repeated_only: true })}>تمرین سؤال‌های تکراری</button>
              <a href={`/courses/${id}/questions`}>بانک سؤال ({fa(map.total_questions)})</a>
            </section>
          </div>
          <div className="stack">
            <section className="card">
              <div className="row" style={{ flexWrap: "nowrap" }}>
                <Ring value={forecast} />
                <div>
                  <b>{progress.readiness_on_exam_day != null ? "آمادگی در روز امتحان" : "آمادگی امروز"}</b>
                  <div className="muted">{forecast == null ? "بعد از اولین آزمون نمایش داده می‌شود" : "بر اساس پاسخ‌های تو"}</div>
                  <div className="muted">{fa(progress.due_cards)} کارت برای مرور امروز</div>
                </div>
              </div>
              <button className="btn" onClick={() => start("mock")}>شروع آزمون شبیه‌سازی</button>
              <button className="btn ghost" onClick={() => start("quick")}>آزمون سریع ۵ سؤالی</button>
              <a className="btn ghost" href="/review">مرور امروز</a>
              <a className="btn ghost" href={`/courses/${id}/tonight`}>شب امتحان</a>
              <a href={`/courses/${id}/essays`}>سؤال‌های تشریحی</a>
              {forecast != null && <ShareCard course={course.title} value={forecast} />}
            </section>
            <form className="card" onSubmit={saveDate}>
              <b>تاریخ امتحان</b>
              {course?.exam_date && <span className="muted">{faDate(course.exam_date)}</span>}
              <div className="row inline"><input type="date" aria-label="تاریخ امتحان" value={date} onChange={e => setDate(e.target.value)} required /><button className="btn small">ذخیره</button></div>
            </form>
            <Leaderboard courseId={id} />
            {progress.weak_topics.length > 0 && <section className="card">
              <b>مباحثی که تمرین لازم دارند</b>
              {progress.weak_topics.slice(0, 3).map((t: any) => <div key={t.topic}><div className="row"><span>{t.topic}</span><span className="muted">{pct(t.accuracy)}</span></div><Meter value={t.accuracy} /></div>)}
            </section>}
          </div>
        </div>
      </div>
    </main>
  );
}

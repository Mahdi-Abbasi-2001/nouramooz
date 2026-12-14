"use client";
import { use, useState } from "react";
import { api } from "@/lib/api";
import { startExam } from "@/lib/exam";
import { ErrorState, Loading, Option, Ring, useLoad } from "@/components/ui";
import { TopicQuestions } from "@/components/community";
import { TopicNotes } from "@/components/notes";
import { Listen } from "@/components/listen";
import { fa } from "@/lib/format";

function Frequent({ q }: { q: any }) {
  const [shown, setShown] = useState(false);
  return (
    <div className="plan-item">
      <div className="row"><span className="pill">در {fa(q.repeat_count)} ترم</span><button className="linkbtn" onClick={() => setShown(!shown)}>{shown ? "پنهان کردن پاسخ" : "نشان دادن پاسخ"}</button></div>
      <div className="q"><bdi>{q.text}</bdi></div>
      {q.options.map((o: string, i: number) => <Option key={i} index={i} text={o} state={shown && i === q.correct_index ? "good" : undefined} disabled />)}
    </div>
  );
}

export default function TopicPage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number(use(params).id);
  const { data: t, error, reload } = useLoad(() => api(`/topics/${id}`), [id]);
  const [msg, setMsg] = useState("");
  if (error) return <main><ErrorState error={error} retry={reload} /></main>;
  if (!t) return <main><Loading /></main>;
  const practise = () => startExam(t.course_id, "practice", { topic_id: t.id }).catch((e: any) => setMsg(e.message));
  return (
    <main>
      <div className="stack">
        <a href={`/courses/${t.course_id}`}>→ {t.course}</a>
        <h1>{t.title}</h1>
        {msg && <p className="error" role="alert">{msg}</p>}
        <div className="cols today side-first">
          <div className="stack">
            <section className="card today-plan">
              <h2>خلاصه درس</h2>
              {t.lesson ? <>
                <p style={{ margin: 0 }}>{t.lesson.summary}</p>
                <b>نکته‌های مهم</b><ul>{t.lesson.points.map((p: string, i: number) => <li key={i}>{p}</li>)}</ul>
                {t.lesson.pitfalls.length > 0 && <><b>اشتباه‌های رایج</b><ul>{t.lesson.pitfalls.map((p: string, i: number) => <li key={i}>{p}</li>)}</ul></>}
                <Listen text={[t.title, t.lesson.summary, ...t.lesson.points, ...t.lesson.pitfalls].join(". ")} />
                <span className="muted">این خلاصه با کمک هوش مصنوعی نوشته و پیش از انتشار بازبینی شده است.</span>
              </> : <span className="muted">خلاصه این مبحث هنوز آماده نشده است. از استاد هوشمند بپرس یا تمرین کن.</span>}
              <div className="row" style={{ justifyContent: "flex-start" }}>
                <button className="btn" onClick={practise}>تمرین این مبحث</button>
                <a className="btn ghost" href={`/tutor?topic=${t.id}&course=${t.course_id}`}>از استاد هوشمند بپرس</a>
              </div>
            </section>
            {t.frequent.length > 0 && <section className="card"><h2>سؤال‌های پرتکرار</h2>{t.frequent.map((q: any) => <Frequent key={q.id} q={q} />)}</section>}
            <TopicQuestions topicId={t.id} />
            <TopicNotes topicId={t.id} />
          </div>
          <div className="stack">
            <section className="card">
              <h2>وضعیت من</h2>
              <div className="row" style={{ flexWrap: "nowrap" }}><Ring value={t.mine.accuracy} />
                <div><div>{fa(t.mine.answered)} سؤال جواب داده‌ای</div><div className="muted">{fa(t.mine.missed)} اشتباه</div></div></div>
            </section>
            <section className="card">
              <h2>در امتحان</h2>
              <div>این مبحث در {fa(t.terms_present)} از {fa(t.term_count)} ترم آمده است.</div>
              <span className="muted">{fa(t.questions)} سؤال در بانک</span>
            </section>
          </div>
        </div>
      </div>
    </main>
  );
}

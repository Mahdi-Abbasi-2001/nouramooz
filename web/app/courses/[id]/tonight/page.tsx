"use client";
import { use, useState } from "react";
import { api } from "@/lib/api";
import { openExam } from "@/lib/exam";
import { ErrorState, Loading, useLoad } from "@/components/ui";
import { Listen } from "@/components/listen";
import { fa } from "@/lib/format";

export default function Tonight({ params }: { params: Promise<{ id: string }> }) {
  const id = use(params).id;
  const { data, error, reload } = useLoad(() => api(`/courses/${id}/exam-night`), [id]);
  const [msg, setMsg] = useState("");
  if (error) return <main><ErrorState error={error} retry={reload} /></main>;
  if (!data) return <main><Loading /></main>;
  async function start() {
    setMsg("");
    try { openExam(await api(`/courses/${id}/exam-night/start`, { method: "POST" })); } catch (e: any) { setMsg(e.message); }
  }
  return (
    <main className="narrow">
      <div className="stack">
        <a href={`/courses/${id}`}>بازگشت به درس</a>
        <h1>شب امتحان: {data.title}</h1>
        <span className="muted">{data.days_left != null ? `${fa(data.days_left)} روز تا امتحان. ` : ""}اول نکته‌ها را مرور کن، بعد تمرین. حدود ۶۰ تا ۹۰ دقیقه.</span>
        <h2>پرتکرارترین مباحث</h2>
        {data.topics.map((t: any) => (
          <section className="card" key={t.id}>
            <div className="row"><b><a href={`/topics/${t.id}`}>{t.title}</a></b><span className="pill">{fa(t.terms)} از {fa(data.term_count)} ترم</span></div>
            {t.points.length > 0 ? <>
              <ul>{t.points.map((p: string) => <li key={p}><bdi>{p}</bdi></li>)}</ul>
              {t.pitfalls.length > 0 && <><span className="muted">دام‌ها</span><ul>{t.pitfalls.map((p: string) => <li key={p}><bdi>{p}</bdi></li>)}</ul></>}
              <Listen text={[t.title, ...t.points, ...t.pitfalls].join(". ")} />
            </> : <span className="muted">درس‌نامه این مبحث هنوز آماده نیست.</span>}
          </section>))}
        <button className="btn" disabled={data.questions === 0} onClick={start}>شروع تمرین شب امتحان ({fa(data.questions)} سؤال)</button>
        <span className="muted">اول سؤال‌هایی که اشتباه زده‌ای می‌آید، بعد پرتکرارترین‌ها.</span>
        {msg && <p className="error">{msg}</p>}
      </div>
    </main>
  );
}

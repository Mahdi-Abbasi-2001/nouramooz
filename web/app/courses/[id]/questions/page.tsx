"use client";
import { use, useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Explanation, Loading, StateBlock, useLoad } from "@/components/ui";
import { fa } from "@/lib/format";

/** For a question whose answer key is missing: students suggest, the admin decides. */
function Votes({ question }: { question: any }) {
  const { data, reload } = useLoad(() => api(`/questions/${question.id}/votes`), [question.id]);
  const [msg, setMsg] = useState("");
  if (!data) return null;
  const total = data.counts?.reduce((a: number, b: number) => a + b, 0);
  return (
    <div className="explain">
      کلید این سؤال را نداریم. به نظر تو کدام درست است؟
      <div className="chips">{question.options.map((_: string, i: number) => (
        <button key={i} className={data.mine === i ? "on" : ""} aria-pressed={data.mine === i}
          onClick={() => api(`/questions/${question.id}/vote`, { body: { choice: i } }).then(reload).catch(e => setMsg(e.message))}>
          گزینه {fa(i + 1)}{data.counts ? ` · ${fa(Math.round((100 * data.counts[i]) / total))}٪` : ""}</button>))}</div>
      {data.counts && <span className="muted">{fa(total)} رأی. این نظر دانشجویان است، نه کلید رسمی.</span>}
      {msg && <span className="error">{msg}</span>}
    </div>
  );
}

function QuestionCard({ q }: { q: any }) {
  const [answer, setAnswer] = useState<any>(null);
  const [reporting, setReporting] = useState(false);
  const [reason, setReason] = useState("");
  const [msg, setMsg] = useState("");
  const show = async () => { try { setAnswer(await api(`/questions/${q.id}`)); } catch (e: any) { setMsg(e.message); } };
  async function report(e: React.FormEvent) {
    e.preventDefault();
    try { await api(`/questions/${q.id}/report`, { body: { reason } }); setReporting(false); setMsg("گزارش ثبت شد. ممنون!"); }
    catch (err: any) { setMsg(err.message); }
  }
  return (
    <article className="card">
      <div className="q"><bdi>{q.text}</bdi></div>
      {q.options.map((o: string, i: number) => (
        <div key={i} className={`opt ${answer?.correct_index === i ? "good" : ""}`} style={{ cursor: "default" }}>
          <span className="mk">{answer?.correct_index === i ? "✓" : fa(i + 1)}</span><bdi>{o}</bdi>
        </div>))}
      <Explanation text={answer?.explanation} citation={answer?.citation} />
      {answer && answer.correct_index == null && <Votes question={q} />}
      <div className="row">
        <span className="muted">ترم {fa(q.term)}</span>
        {q.repeat_count > 1 && <span className="pill">در {fa(q.repeat_count)} ترم آمده</span>}
      </div>
      <div className="row">
        {!answer && <button className="btn small" onClick={show}>نمایش پاسخ</button>}
        <button className="btn ghost small" onClick={() => setReporting(!reporting)}>گزارش اشتباه</button>
      </div>
      {reporting && <form className="row inline" onSubmit={report}><input value={reason} onChange={e => setReason(e.target.value)} placeholder="توضیح کوتاه…" aria-label="توضیح اشتباه" required /><button className="btn small">ارسال</button></form>}
      {msg && <p className="muted" role="status">{msg}</p>}
    </article>
  );
}

export default function Bank({ params }: { params: Promise<{ id: string }> }) {
  const id = use(params).id;
  const [topic, setTopic] = useState<number | null>(null);
  const [repeated, setRepeated] = useState(false);
  const topics = useLoad<any[]>(() => api(`/courses/${id}/topics`), [id]);
  const { data, error, reload } = useLoad<any[]>(() => {
    const q = new URLSearchParams({ repeated_only: String(repeated), limit: "200" });
    if (topic) q.set("topic_id", String(topic));
    return api(`/courses/${id}/questions?${q}`);
  }, [id, topic, repeated]);
  return (
    <main className="narrow">
      <div className="stack">
        <a href={`/courses/${id}`}>بازگشت به درس</a>
        <h1>بانک سؤال</h1>
        <div className="chips">
          <button className={topic === null ? "on" : ""} onClick={() => setTopic(null)}>همه</button>
          {topics.data?.map(t => <button key={t.id} className={topic === t.id ? "on" : ""} onClick={() => setTopic(t.id)}>{t.title}</button>)}
          <button className={repeated ? "on" : ""} onClick={() => setRepeated(!repeated)} aria-pressed={repeated}>فقط تکراری‌ها</button>
        </div>
        {error ? <ErrorState error={error} retry={reload} /> : !data ? <Loading /> :
          data.length === 0 ? <StateBlock icon="?" title="سؤالی با این فیلتر نیست" /> : data.map(q => <QuestionCard key={q.id} q={q} />)}
      </div>
    </main>
  );
}

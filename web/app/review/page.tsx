"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Explanation, Loading, Meter, Option, StateBlock, useLoad } from "@/components/ui";
import { fa, faDate } from "@/lib/format";

export default function Review() {
  const { data, error, reload } = useLoad(() => {
    const course = Number(new URLSearchParams(location.search).get("course"));
    return api(course ? `/review/queue?course_id=${course}&limit=100` : "/review/queue");
  }, []);
  const [i, setI] = useState(0);
  const [fb, setFb] = useState<any>(null);
  const [chosen, setChosen] = useState<number | null>(null);
  const [err, setErr] = useState("");

  if (error) return <main className="narrow"><ErrorState error={error} retry={reload} /></main>;
  if (!data) return <main className="narrow"><Loading /></main>;
  const cards = data.cards;
  if (i >= cards.length) return (
    <main className="narrow"><StateBlock icon="✓" title={cards.length ? "همه را مرور کردی" : "امروز کارتی برای مرور نیست"}>
      <p className="muted">فردا دوباره سر بزن.</p><a className="btn" href="/dashboard">آزمون سریع از یک درس</a>
    </StateBlock></main>
  );
  const c = cards[i];
  async function answer(k: number) {
    setErr(""); setChosen(k);
    try { setFb(await api(`/review/${c.card_id}/answer`, { body: { chosen_index: k } })); }
    catch (e: any) { setChosen(null); setErr("پاسخ ثبت نشد. دوباره امتحان کن."); }
  }
  return (
    <main className="narrow">
      <div className="stack">
        <div className="row"><h1>مرور امروز</h1><span className="muted">{fa(i + 1)} از {fa(cards.length)}</span></div>
        <Meter value={(i + 1) / cards.length} />
        <div className="card"><div className="q"><bdi>{c.text}</bdi></div></div>
        {c.options.map((o: string, k: number) => (
          <Option key={k} index={k} text={o} onClick={() => answer(k)} disabled={chosen !== null}
            state={fb ? (k === fb.correct_index ? "good" : k === chosen ? "bad" : undefined) : undefined} />))}
        {err && <p className="error" role="alert">{err}</p>}
        {fb && <>
          <Explanation text={fb.explanation} citation={fb.citation} />
          <p className="muted">مرور بعدی: {faDate(fb.next_due)}</p>
          <button className="btn" onClick={() => { setFb(null); setChosen(null); setI(i + 1); }}>بعدی</button>
        </>}
      </div>
    </main>
  );
}

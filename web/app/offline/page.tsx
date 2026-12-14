"use client";
import { useEffect, useState } from "react";
import { Option, StateBlock } from "@/components/ui";
import { Pack, savedPacks } from "@/lib/offline";
import { fa, faDate } from "@/lib/format";

function Question({ q }: { q: any }) {
  const [chosen, setChosen] = useState<number | null>(null);
  return (
    <article className="card">
      <div className="q"><bdi>{q.text}</bdi></div>
      {q.options.map((o: string, i: number) => <Option key={i} index={i} text={o} disabled={chosen !== null}
        state={chosen === null ? undefined : i === q.correct_index ? "good" : i === chosen ? "bad" : undefined} onClick={() => setChosen(i)} />)}
      {chosen !== null && q.explanation && <div className="explain">{q.explanation}{q.citation && <div><span className="pill">{q.citation}</span></div>}</div>}
      {q.repeats > 1 && <span className="pill">در {fa(q.repeats)} ترم آمده</span>}
    </article>
  );
}

function Course({ pack }: { pack: Pack }) {
  const [topic, setTopic] = useState<number | null>(null);
  const [count, setCount] = useState(10);
  const t = pack.topics.find(x => x.id === topic);
  const list = pack.questions.filter(q => !topic || q.topic_id === topic);
  return <>
    <h2>{pack.title}</h2>
    <span className="muted">ذخیره‌شده در {faDate(pack.saved)}. پاسخ‌هایت اینجا ثبت نمی‌شود.</span>
    <select aria-label="مبحث" value={topic ?? ""} onChange={e => { setTopic(e.target.value ? Number(e.target.value) : null); setCount(10); }}>
      <option value="">همه مباحث</option>{pack.topics.map(x => <option key={x.id} value={x.id}>{x.title}</option>)}</select>
    {t?.summary && <section className="card"><p style={{ margin: 0 }}>{t.summary}</p><ul>{t.points.map((p: string, i: number) => <li key={i}>{p}</li>)}</ul></section>}
    {list.slice(0, count).map(q => <Question key={q.id} q={q} />)}
    {count < list.length && <button className="btn ghost" onClick={() => setCount(count + 10)}>سؤال‌های بیشتر</button>}
  </>;
}

export default function Offline() {
  const [packs, setPacks] = useState<Pack[] | null>(null);
  useEffect(() => { setPacks(savedPacks()); }, []);
  if (!packs) return <main />;
  return (
    <main className="narrow">
      <div className="stack">
        <h1>مطالعه بدون اینترنت</h1>
        {packs.length === 0 ? <StateBlock icon="+" title="چیزی ذخیره نشده"><a className="btn" href="/settings">ذخیره یک درس</a></StateBlock>
          : packs.map(p => <Course key={p.id} pack={p} />)}
      </div>
    </main>
  );
}

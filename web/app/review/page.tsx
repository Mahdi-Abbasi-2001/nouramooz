"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function Review() {
  const [cards, setCards] = useState<any[]>([]);
  const [i, setI] = useState(0);
  const [fb, setFb] = useState<any>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => { api("/review/queue").then(r => { setCards(r.cards); setLoaded(true); }); }, []);
  async function answer(idx: number) {
    setFb(await api(`/review/${cards[i].card_id}/answer`, { body: { chosen_index: idx } }));
  }
  function next() { setFb(null); setI(i + 1); }

  if (!loaded) return <main><p>در حال بارگذاری…</p></main>;
  if (i >= cards.length) return <main><h1>مرور امروز</h1><p>{cards.length ? "تمام شد. آفرین!" : "امروز کارتی برای مرور نیست."}</p></main>;
  const c = cards[i];
  return (
    <main>
      <h1>مرور امروز ({i + 1} از {cards.length})</h1>
      <p>{c.text}</p>
      {c.options.map((o: string, k: number) => <div key={k}><button disabled={!!fb} onClick={() => answer(k)}>{o}</button></div>)}
      {fb && <>
        <p>{fb.is_correct ? "درست ✓" : `نادرست ✗ — پاسخ درست: ${c.options[fb.correct_index]}`}</p>
        {fb.explanation && <p>{fb.explanation} {fb.citation && <small>({fb.citation})</small>}</p>}
        <button onClick={next}>بعدی</button>
      </>}
    </main>
  );
}

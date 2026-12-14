"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useLoad } from "@/components/ui";
import { fa } from "@/lib/format";

export function Streak({ streak }: { streak: { current: number; best: number; today: boolean } }) {
  if (!streak.best) return null;
  return (
    <span className="pill" title={`بهترین: ${fa(streak.best)} روز`}>
      {streak.current ? `🔥 ${fa(streak.current)} روز پشت سر هم${streak.today ? "" : "؛ امروز هم بخوان"}` : `رکورد تو ${fa(streak.best)} روز است`}
    </span>
  );
}

export function Leaderboard({ courseId }: { courseId: number }) {
  const { data, reload } = useLoad(() => api(`/courses/${courseId}/leaderboard`), [courseId]);
  const [msg, setMsg] = useState("");
  if (!data) return null;
  async function join(on: boolean) {
    setMsg("");
    try { await api("/me/leaderboard", { method: "PUT", body: { on } }); await reload(); }
    catch (e: any) { setMsg(/name first/.test(e.message) ? "اول در داشبورد نام خودت را ثبت کن." : e.message); }
  }
  const row = (r: any) => <div className="row" key={r.rank}><span>{fa(r.rank)}. <bdi>{r.name}</bdi>{r.me ? " (تو)" : ""}</span><b>{fa(r.solved)}</b></div>;
  return (
    <section className="card">
      <b>جدول هفته</b>
      <span className="muted">تعداد سؤال‌های متفاوتی که در هفت روز گذشته درست جواب داده شده. فقط کسانی که بخواهند دیده می‌شوند.</span>
      {data.top.length === 0 ? <span className="muted">هنوز کسی در جدول نیست.</span> : data.top.map(row)}
      {data.mine && data.mine.rank > 10 && row(data.mine)}
      {data.joined && !data.mine && <span className="muted">نام تو ثبت شده است و بعد از اولین جواب درستِ این هفته در جدول می‌آید.</span>}
      <button className="linkbtn" onClick={() => join(!data.joined)}>{data.joined ? "نامم را از جدول بردار" : "من هم در جدول باشم (با نامم)"}</button>
      {msg && <span className="error">{msg}</span>}
    </section>
  );
}

/** A picture of the student's readiness, drawn in the browser; nothing is uploaded. */
export function ShareCard({ course, value }: { course: string; value: number }) {
  const [msg, setMsg] = useState("");
  async function share() {
    await document.fonts.ready;
    const c = document.createElement("canvas");
    c.width = c.height = 1080;
    const g = c.getContext("2d")!;
    const font = getComputedStyle(document.body).fontFamily;
    g.fillStyle = "#f4f8fb"; g.fillRect(0, 0, 1080, 1080);
    g.lineWidth = 46; g.lineCap = "round";
    g.strokeStyle = "#e0eff8"; g.beginPath(); g.arc(540, 500, 260, 0, Math.PI * 2); g.stroke();
    g.strokeStyle = "#3c96c8"; g.beginPath(); g.arc(540, 500, 260, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * value); g.stroke();
    g.fillStyle = "#172733"; g.textAlign = "center"; g.textBaseline = "middle"; g.direction = "rtl";
    g.font = `700 150px ${font}`; g.fillText(`${fa(Math.round(value * 100))}٪`, 540, 505);
    g.font = `700 56px ${font}`; g.fillText(`آمادگی من در ${course}`, 540, 150, 1000);
    g.fillStyle = "#216a93"; g.font = `700 48px ${font}`; g.fillText("نورآموز", 540, 940);
    const blob: Blob = await new Promise(r => c.toBlob(b => r(b!), "image/png"));
    const file = new File([blob], "nouramooz.png", { type: "image/png" });
    try {
      if (navigator.canShare?.({ files: [file] })) await navigator.share({ files: [file] });
      else { const a = document.createElement("a"); a.href = URL.createObjectURL(file); a.download = file.name; a.click(); URL.revokeObjectURL(a.href); setMsg("تصویر ذخیره شد"); }
    } catch { /* the student closed the share sheet */ }
  }
  return <><button className="btn ghost small" onClick={share}>ساخت تصویر برای اشتراک</button>{msg && <span className="muted" role="status">{msg}</span>}</>;
}

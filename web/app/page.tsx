"use client";
import { useEffect, useState } from "react";
import { api, getToken, setToken } from "@/lib/api";
import { ErrorState, Loading, StateBlock, useLoad } from "@/components/ui";
import { fa, utc } from "@/lib/format";

function Login({ expired }: { expired: boolean }) {
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(""); setBusy(true);
    try {
      if (!sent) { await api("/auth/request-otp", { body: { phone } }); setSent(true); }
      else { const r = await api("/auth/verify", { body: { phone, code } }); setToken(r.token); location.href = "/"; }
    } catch (err: any) { setError(err.message === "offline" ? "اینترنت وصل نیست." : err.message); }
    setBusy(false);
  }
  return (
    <main className="narrow">
      <form className="stack" onSubmit={submit}>
        <StateBlock icon="☀" title={sent ? "کد را وارد کن" : "نورآموز"}>
          <p className="muted">{expired && !sent ? "برای امنیت حسابت، دوباره وارد شو." : sent ? <>کد ۵ رقمی به <bdi>{phone}</bdi> پیامک شد</> : "سؤال‌های پرتکرار امتحانت را بشناس"}</p>
        </StateBlock>
        {!sent ? (
          <input key="phone" dir="ltr" inputMode="tel" autoComplete="tel" placeholder="09123456789" aria-label="شماره موبایل" value={phone} onChange={e => setPhone(e.target.value)} required />
        ) : (
          <input key="code" dir="ltr" inputMode="numeric" autoComplete="one-time-code" maxLength={5} aria-label="کد ورود" value={code} onChange={e => setCode(e.target.value)} required autoFocus />
        )}
        {error && <p className="error">{error}</p>}
        <button className="btn" disabled={busy}>{sent ? "ورود" : "دریافت کد ورود"}</button>
        {sent && <button type="button" className="btn ghost" onClick={() => { setSent(false); setCode(""); setError(""); }}>تغییر شماره</button>}
      </form>
    </main>
  );
}

function CourseList() {
  const { data, error, reload } = useLoad<any[]>(() => api("/courses"), []);
  if (error) return <main><ErrorState error={error} retry={reload} /></main>;
  if (!data) return <main><Loading /></main>;
  const mine = data.filter(c => c.enrolled), others = data.filter(c => !c.enrolled);
  async function add(id: number) { await api(`/courses/${id}/enroll`, { body: {} }); reload(); }
  const card = (c: any) => {
    const days = c.exam_date ? Math.max(0, Math.floor((utc(c.exam_date).getTime() - Date.now()) / 86400000)) : null;
    return (
      <div className="card" key={c.id}>
        <div className="row"><h2><a href={`/courses/${c.id}`} style={{ color: "inherit" }}>{c.title}</a></h2>{days != null && <span className="pill">{fa(days)} روز تا امتحان</span>}</div>
        <div className="row"><span className="muted">{fa(c.question_count)} سؤال</span>
          {c.enrolled ? <a className="btn small" href={`/courses/${c.id}`}>ادامه</a> : <button className="btn ghost small" onClick={() => add(c.id)}>افزودن به درس‌های من</button>}</div>
      </div>
    );
  };
  return (
    <main>
      <div className="stack">
        <h1>درس‌های من</h1>
        {data.length === 0 && <StateBlock icon="?" title="هنوز درسی اضافه نشده است"><a className="btn" href="/submit">ارسال نمونه سوال</a></StateBlock>}
        {mine.length === 0 && data.length > 0 && <p className="muted">یک درس را از فهرست زیر اضافه کن.</p>}
        <div className="cols">{mine.map(card)}</div>
        {others.length > 0 && <><p className="muted">درس‌های دیگر</p><div className="cols">{others.map(card)}</div></>}
      </div>
    </main>
  );
}

export default function Home() {
  const [auth, setAuth] = useState<{ authed: boolean; expired: boolean } | null>(null);
  useEffect(() => { setAuth({ authed: !!getToken(), expired: new URLSearchParams(location.search).has("expired") }); }, []);
  if (!auth) return <main><Loading /></main>;
  return auth.authed ? <CourseList /> : <Login expired={auth.expired} />;
}

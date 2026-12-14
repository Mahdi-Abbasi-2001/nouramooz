"use client";
import { useEffect, useState } from "react";
import { api, getToken, setToken } from "@/lib/api";
import { StateBlock } from "@/components/ui";
import { home } from "@/lib/roles";

export default function Login() {
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [shown, setShown] = useState(""); // the code, while there is no SMS provider
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [expired, setExpired] = useState(false);
  useEffect(() => {
    setExpired(new URLSearchParams(location.search).has("expired"));
    if (getToken()) api("/auth/me").then(me => { location.href = home(me); }).catch(() => {});
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(""); setBusy(true);
    try {
      if (!sent) { const r = await api("/auth/request-otp", { body: { phone } }); setShown(r.code ?? ""); setSent(true); }
      else { const r = await api("/auth/verify", { body: { phone, code } }); setToken(r.token); location.href = home(await api("/auth/me")); }
    } catch (err: any) { setError(err.message === "offline" ? "اینترنت وصل نیست." : err.message); }
    setBusy(false);
  }
  return (
    <main className="narrow">
      <form className="stack" onSubmit={submit}>
        <StateBlock icon="☀" title={sent ? "کد را وارد کن" : "ورود به نورآموز"}>
          <p className="muted">{expired && !sent ? "برای امنیت حسابت، دوباره وارد شو." : sent ? (shown ? <>نسخه آزمایشی است و پیامک نداریم. کد ورود تو: <bdi>{shown}</bdi></> : <>کد ۵ رقمی به <bdi>{phone}</bdi> پیامک شد</>) : "با شماره موبایل وارد شو"}</p>
        </StateBlock>
        {!sent
          ? <input key="phone" dir="ltr" inputMode="tel" autoComplete="tel" placeholder="09123456789" aria-label="شماره موبایل" value={phone} onChange={e => setPhone(e.target.value)} required />
          : <input key="code" dir="ltr" inputMode="numeric" autoComplete="one-time-code" maxLength={5} aria-label="کد ورود" value={code} onChange={e => setCode(e.target.value)} required autoFocus />}
        {error && <p className="error">{error}</p>}
        <button className="btn" disabled={busy}>{sent ? "ورود" : "دریافت کد ورود"}</button>
        {sent && <button type="button" className="btn ghost" onClick={() => { setSent(false); setShown(""); setCode(""); setError(""); }}>تغییر شماره</button>}
      </form>
    </main>
  );
}

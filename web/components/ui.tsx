"use client";
import { useCallback, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { OFFLINE, api, getToken, logout } from "@/lib/api";
import { fa } from "@/lib/format";

/** Display choices kept on this device. */
export function applyPrefs() {
  try {
    const root = document.documentElement;
    for (const key of ["mode", "text", "lite"]) {
      const value = localStorage.getItem(key);
      if (value) root.dataset[key] = value; else delete root.dataset[key];
    }
  } catch {}
}

export function Header() {
  const path = usePathname();
  const [me, setMe] = useState<any>(null);
  const [signedOut, setSignedOut] = useState(false); // not merely unreachable: there is no login at all
  useEffect(() => {
    applyPrefs();
    navigator.serviceWorker?.register("/sw.js").catch(() => {});
    setSignedOut(!getToken());
    if (getToken()) api("/auth/me").then(setMe).catch(() => {});
  }, []);
  function toggle() {
    const next = document.documentElement.dataset.mode === "dark" ? "light" : "dark";
    document.documentElement.dataset.mode = next;
    try { localStorage.setItem("mode", next); } catch {}
  }
  const link = (href: string, label: string) => <a href={href} className={path === href ? "on" : ""}>{label}</a>;
  return (
    <header className="top">
      <a className="brand" href="/">نورآموز</a>
      <nav>
        {me && <>{link("/dashboard", "داشبورد")}{link("/review", "مرور امروز")}{link("/tutor", "استاد هوشمند")}{link("/plan", "برنامه ترم")}{link("/groups", "گروه‌ها")}{link("/tickets", "درخواست‌ها")}{link("/bale", "بله")}{link("/settings", "تنظیمات")}</>}
        {me?.is_teacher && link("/teacher", "استاد")}
        {me?.is_admin && link("/admin", "مدیریت")}
        {!me && signedOut && path !== "/login" && link("/login", "ورود")}
        {!me && !signedOut && link("/offline", "مطالعه بدون اینترنت")}
        <button className="linkbtn" onClick={toggle}>حالت تیره/روشن</button>
        {me && <button className="linkbtn" onClick={() => logout()}>خروج</button>}
      </nav>
    </header>
  );
}

export function StateBlock({ icon, title, children }: { icon: string; title: string; children?: React.ReactNode }) {
  return <div className="state"><div className="dot" aria-hidden="true">{icon}</div><h2>{title}</h2>{children}</div>;
}

export function Loading() {
  return (
    <div className="stack" role="status" aria-label="در حال بارگذاری">
      <div className="sk" style={{ height: 34, width: "45%" }} /><div className="sk" style={{ height: 130 }} /><div className="sk" style={{ height: 240 }} />
    </div>
  );
}

export function ErrorState({ error, retry }: { error: string; retry: () => void }) {
  const off = error === OFFLINE;
  return (
    <StateBlock icon="!" title={off ? "اینترنت وصل نیست" : "مشکلی پیش آمد"}>
      <p className="muted">{off ? "اتصال را بررسی کن و دوباره امتحان کن." : error}</p>
      <button className="btn" onClick={retry}>تلاش دوباره</button>
    </StateBlock>
  );
}

/** Load data for a page: {data, error, reload}. */
export function useLoad<T = any>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(async () => {
    setError("");
    try { setData(await load()); } catch (e: any) { setError(e.message); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => { reload(); }, [reload]);
  return { data, error, reload };
}

export function Ring({ value }: { value: number | null }) {
  const p = value == null ? 0 : Math.round(value * 100);
  return (
    <div className="ring" style={{ "--p": `${p}%` } as React.CSSProperties} role="img" aria-label={`آمادگی ${p} درصد`}>
      <b>{value == null ? "—" : `${fa(p)}٪`}</b>
    </div>
  );
}

export const Meter = ({ value }: { value: number }) => <div className="meter" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(value * 100)}><i style={{ width: `${Math.round(value * 100)}%` }} /></div>;

/** Topic x term circles; the number is how many questions that topic had in that term. */
export function Heatmap({ map, onTopic }: { map: any; onTopic: (topicId: number) => void }) {
  const terms: string[] = map.terms.slice(-4);
  return (
    <div className="hm" style={{ "--terms": terms.length } as React.CSSProperties}>
      <span />{terms.map(t => <span key={t} className="term">{fa(t)}</span>)}
      {map.topics.map((t: any) => (
        <div key={t.topic_id ?? "none"} style={{ display: "contents" }}>
          <button className="name" disabled={!t.topic_id} onClick={() => onTopic(t.topic_id)} title="صفحه مبحث">
            {t.title}<small>{fa(t.terms_present)} از {fa(map.terms.length)} ترم</small>
          </button>
          {terms.map(term => {
            const n = t.per_term[term] || 0;
            return <b key={term} className={`l${Math.min(n, 3)}`} aria-label={`${t.title}، ترم ${fa(term)}: ${fa(n)} سؤال`} role="img">{n ? fa(n) : ""}</b>;
          })}
        </div>
      ))}
    </div>
  );
}

/** One multiple-choice option. <bdi> keeps English text in the right order inside the RTL layout. */
export function Option({ index, text, state, onClick, disabled }:
  { index: number; text: string; state?: "sel" | "good" | "bad"; onClick?: () => void; disabled?: boolean }) {
  return (
    <button className={`opt ${state || ""}`} onClick={onClick} disabled={disabled}>
      <span className="mk">{state === "good" ? "✓" : state === "bad" ? "✕" : fa(index + 1)}</span><bdi>{text}</bdi>
    </button>
  );
}

export const Explanation = ({ text, citation }: { text?: string | null; citation?: string | null }) =>
  text ? <div className="explain">{text}{citation && <div><span className="pill">{citation}</span></div>}</div> : null;

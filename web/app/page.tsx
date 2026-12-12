"use client";
import { useEffect, useState } from "react";
import { getToken } from "@/lib/api";

const FEATURES = [
  ["بانک سؤال از امتحان‌های قبلی", "سؤال‌های ترم‌های گذشته، مرتب و قابل جست‌وجو، با کلید پاسخ."],
  ["نقشه مباحث پرتکرار", "ببین کدام مبحث و کدام سؤال در ترم‌های بیشتری تکرار شده است."],
  ["آزمون شبیه‌سازی", "آزمون زمان‌دار با ترکیب مباحثی شبیه امتحان‌های گذشته."],
  ["مرور هوشمند", "سؤال‌هایی که اشتباه زده‌ای، درست سر وقت دوباره برمی‌گردند."],
  ["برنامه امروز", "هر روز می‌گوید چه چیزی بخوانی و چرا."],
  ["همراه استاد", "استاد پیشرفت دانشجویان کلاس خودش را در همان درس می‌بیند."],
];
const STEPS = [["وارد شو", "فقط با شماره موبایل."], ["درس را انتخاب کن", "نقشه مباحث و بانک سؤال همان درس را ببین."], ["تمرین و مرور کن", "آزمون بده؛ اشتباه‌ها خودشان به مرور اضافه می‌شوند."]];

export default function Landing() {
  const [authed, setAuthed] = useState(false);
  useEffect(() => setAuthed(!!getToken()), []);
  const cta = authed ? <a className="btn" href="/dashboard">رفتن به داشبورد</a> : <a className="btn" href="/login">شروع کن</a>;
  return (
    <main>
      <section className="hero">
        <div className="stack">
          <h1>با سؤال‌های امتحان‌های قبلی، هدفمند بخوان</h1>
          <p>نورآموز نمونه سوال‌ها را به بانک سؤال تبدیل می‌کند، پرتکرارها را نشان می‌دهد و تا روز امتحان همراه مرور توست.</p>
          <div className="row" style={{ justifyContent: "flex-start" }}>{cta}<a className="btn ghost" href="#how">چطور کار می‌کند؟</a></div>
        </div>
        <div className="card" aria-hidden="true">
          <div className="row"><b>مباحث پرتکرار</b><span className="pill">نمونه نمایشی</span></div>
          <div className="hm" style={{ "--terms": 4 } as React.CSSProperties}>
            {[["مبحث اول", [2, 3, 2, 3]], ["مبحث دوم", [1, 2, 1, 2]], ["مبحث سوم", [1, 0, 1, 1]], ["مبحث چهارم", [0, 1, 0, 0]]].map(([t, c]) => (
              <div key={t as string} style={{ display: "contents" }}><span>{t as string}</span>{(c as number[]).map((n, i) => <b key={i} className={`l${n}`} />)}</div>))}
          </div>
        </div>
      </section>
      <section className="stack section">
        <h2>چه کاری برایت انجام می‌دهد</h2>
        <div className="grid3">{FEATURES.map(([t, d]) => <div className="card" key={t}><b>{t}</b><span className="muted">{d}</span></div>)}</div>
      </section>
      <section className="stack section" id="how">
        <h2>سه قدم</h2>
        <div className="grid3">{STEPS.map(([t, d], i) => <div className="card" key={t}><span className="pill" style={{ alignSelf: "flex-start" }}>{["۱", "۲", "۳"][i]}</span><b>{t}</b><span className="muted">{d}</span></div>)}</div>
        <div className="row" style={{ justifyContent: "center" }}>{cta}</div>
      </section>
      <footer className="muted section">نورآموز یک پروژه دانشجویی برای دانشجویان پیام نور است و وابستگی رسمی به دانشگاه ندارد. نقشه مباحث و پرتکرارها بر اساس امتحان‌های گذشته است و پیش‌بینی قطعی امتحان نیست.</footer>
    </main>
  );
}

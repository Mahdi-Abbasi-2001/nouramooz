"use client";
import { useEffect, useState } from "react";
import { getToken } from "@/lib/api";

const FEATURES = [
  ["یادگیری", "هر مبحث صفحه خودش را دارد: خلاصه درس، سؤال‌های مهم و استاد هوشمندی که رفع اشکال می‌کند."],
  ["تمرین", "بانک سؤال، آزمون شبیه‌سازی، مباحث پرتکرار و مرور به‌موقع اشتباه‌ها."],
  ["برنامه‌ریزی", "برنامه امروز و برنامه ترم، با مربی هوشمندی که آن را با پیشرفتت تنظیم می‌کند."],
  ["همیاری", "پرسش و پاسخ هر مبحث، گروه‌های مطالعه و یادداشت‌های مشترک."],
  ["کلاس", "استاد کلاس می‌سازد، تکلیف و اطلاعیه می‌دهد و مباحث ضعیف کلاس را می‌بیند."],
  ["همه‌جا همراه", "روی وب و ربات «بله»، با امکان مطالعه آفلاین."],
];
const DAY = [["برنامه", "امروز چه بخوانم؟"], ["استاد هوشمند", "این مفهوم را ساده‌تر بگو"], ["گروه مطالعه", "کی مبحث دوم را خوانده؟"], ["کلاس", "تکلیف تازه از استاد"]];
const STEPS = [["وارد شو", "فقط با شماره موبایل."], ["درس‌هایت را انتخاب کن", "تاریخ امتحان را هم بگو تا برنامه‌ات ساخته شود."], ["یاد بگیر و پیش برو", "بخوان، بپرس، تمرین کن و پیشرفتت را ببین."]];

export default function Landing() {
  const [authed, setAuthed] = useState(false);
  useEffect(() => setAuthed(!!getToken()), []);
  const cta = authed ? <a className="btn" href="/dashboard">رفتن به داشبورد</a> : <a className="btn" href="/login">شروع کن</a>;
  return (
    <main>
      <section className="hero">
        <div className="stack">
          <h1>یادگیری در پیام نور، یک‌جا و هوشمند</h1>
          <p>نورآموز پلتفرمی مبتنی بر هوش مصنوعی برای دانشجویان و استادان است: درس خواندن، تمرین، برنامه‌ریزی، رفع اشکال، همیاری و کلاس در یک جا.</p>
          <div className="row" style={{ justifyContent: "flex-start" }}>{cta}<a className="btn ghost" href="#how">چطور کار می‌کند؟</a></div>
        </div>
        <div className="card stack" aria-hidden="true">
          <div className="row"><b>یک روز با نورآموز</b><span className="pill">نمونه نمایشی</span></div>
          {DAY.map(([t, d]) => <div className="row" key={t}><span className="pill">{t}</span><span>{d}</span></div>)}
        </div>
      </section>
      <section className="stack section">
        <h2>همه مسیر یادگیری در یک پلتفرم</h2>
        <div className="grid3">{FEATURES.map(([t, d]) => <div className="card" key={t}><b>{t}</b><span className="muted">{d}</span></div>)}</div>
      </section>
      <section className="stack section" id="how">
        <h2>سه قدم</h2>
        <div className="grid3">{STEPS.map(([t, d], i) => <div className="card" key={t}><span className="pill" style={{ alignSelf: "flex-start" }}>{["۱", "۲", "۳"][i]}</span><b>{t}</b><span className="muted">{d}</span></div>)}</div>
        <div className="row" style={{ justifyContent: "center" }}>{cta}</div>
      </section>
      <footer className="muted section">نورآموز یک پروژه دانشجویی برای دانشجویان پیام نور است و وابستگی رسمی به دانشگاه ندارد. پاسخ‌های هوش مصنوعی ممکن است خطا داشته باشند و مباحث پرتکرار پیش‌بینی قطعی امتحان نیست.</footer>
    </main>
  );
}

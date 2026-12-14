"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, useLoad } from "@/components/ui";
import { fa, pct } from "@/lib/format";

function download(name: string, rows: (string | number)[][]) {
  // the BOM makes spreadsheet programs read Persian correctly
  const csv = "﻿" + rows.map(r => r.map(v => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = name; a.click(); URL.revokeObjectURL(a.href);
}

function Report({ courseId }: { courseId: number }) {
  const { data, error, reload } = useLoad(() => api(`/admin/courses/${courseId}/repetition-report`), [courseId]);
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  return (
    <section className="card">
      <h2>گزارش تکرار سؤال: {data.course}</h2>
      <span className="muted">{fa(data.questions)} سؤال از {fa(data.terms)} ترم · {fa(data.repeated_questions)} سؤال تکراری · نرخ تکرار {pct(data.repetition_rate)}</span>
      <div className="table"><table><thead><tr><th>مبحث</th><th>سؤال</th><th>ترم</th></tr></thead>
        <tbody>{data.topics.map((t: any) => <tr key={t.title}><td>{t.title}</td><td>{fa(t.questions)}</td><td>{fa(t.terms_present)} ({pct(t.share_of_terms)})</td></tr>)}</tbody></table></div>
      {data.groups_by_terms.filter((g: any) => g.terms > 1).map((g: any) => <span className="muted" key={g.terms}>{fa(g.groups)} سؤال در {fa(g.terms)} ترم آمده است.</span>)}
      <div className="row" style={{ justifyContent: "flex-start" }}>
        <button className="btn small" onClick={() => download(`repetition-${courseId}.csv`, [["مبحث", "سؤال", "ترم", "سهم ترم‌ها"], ...data.topics.map((t: any) => [t.title, t.questions, t.terms_present, t.share_of_terms])])}>دریافت CSV</button>
        <button className="btn ghost small" onClick={() => window.print()}>چاپ</button>
      </div>
    </section>
  );
}

export default function Research() {
  const { data, error, reload } = useLoad(async () => ({ subjects: await api("/admin/subjects"), weeks: await api("/admin/evidence") }), []);
  const [course, setCourse] = useState(0);
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  const cols = ["week", "active_users", "returning_users", "new_users", "exams_finished", "answers"];
  const names = ["هفته", "فعال", "بازگشتی", "جدید", "آزمون", "پاسخ"];
  return <>
    <section className="card">
      <h2>استفاده هفتگی (شش ماه اخیر)</h2>
      <span className="muted">فقط جمع‌ها؛ هیچ نام یا شماره‌ای ندارد. حساب‌های مدیر حساب نمی‌شوند.</span>
      <div className="table"><table><thead><tr>{names.map(n => <th key={n}>{n}</th>)}</tr></thead>
        <tbody>{data.weeks.map((w: any) => <tr key={w.week}>{cols.map(c => <td key={c}>{c === "week" ? new Date(w.week).toLocaleDateString("fa-IR") : fa(w[c])}</td>)}</tr>)}</tbody></table></div>
      <div><button className="btn small" onClick={() => download("usage.csv", [cols, ...data.weeks.map((w: any) => cols.map(c => w[c]))])}>دریافت CSV</button></div>
    </section>
    <select aria-label="درس" value={course} onChange={e => setCourse(Number(e.target.value))}>
      <option value={0}>گزارش تکرار کدام درس؟</option>{data.subjects.map((c: any) => <option key={c.id} value={c.id}>{c.title}</option>)}</select>
    {course > 0 && <Report key={course} courseId={course} />}
  </>;
}

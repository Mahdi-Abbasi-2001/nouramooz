"use client";
import { use, useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function CoursePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [map, setMap] = useState<any>(null);
  const [topics, setTopics] = useState<any[]>([]);
  const [progress, setProgress] = useState<any>(null);
  const [questions, setQuestions] = useState<any[]>([]);
  const [topicId, setTopicId] = useState("");
  const [repeatedOnly, setRepeatedOnly] = useState(false);
  const [examDate, setExamDate] = useState("");
  const [msg, setMsg] = useState("");
  const [title, setTitle] = useState("");

  useEffect(() => {
    api("/courses").then((cs: any[]) => setTitle(cs.find(c => String(c.id) === id)?.title || ""));
    api(`/courses/${id}/topic-map`).then(setMap);
    api(`/courses/${id}/topics`).then(setTopics);
    api(`/review/progress/${id}`).then(setProgress);
  }, [id]);
  useEffect(() => {
    const q = new URLSearchParams({ repeated_only: String(repeatedOnly) });
    if (topicId) q.set("topic_id", topicId);
    api(`/courses/${id}/questions?${q}`).then(setQuestions);
  }, [id, topicId, repeatedOnly]);

  async function start(kind: string, extra: object = {}) {
    try {
      const r = await api("/exams", { body: { course_id: Number(id), kind, ...extra } });
      sessionStorage.setItem(`exam-${r.attempt_id}`, JSON.stringify(r));
      location.href = `/exam/${r.attempt_id}`;
    } catch (e: any) { setMsg(e.message); }
  }
  async function enroll() {
    await api(`/courses/${id}/enroll`, { body: { exam_date: examDate ? new Date(examDate).toISOString() : null } });
    setMsg("ذخیره شد"); setProgress(await api(`/review/progress/${id}`));
  }
  const pct = (x: number | null) => x == null ? "—" : `${Math.round(x * 100)}٪`;

  return (
    <main>
      <h1>{title || `درس ${id}`}</h1>
      {msg && <p>{msg}</p>}
      <h2>آزمون</h2>
      <button onClick={() => start("mock")}>آزمون شبیه‌سازی</button>{" "}
      <button onClick={() => start("quick")}>آزمون سریع (۵ سؤال)</button>{" "}
      <button onClick={() => start("practice", { repeated_only: true })}>تمرین سؤال‌های تکراری</button>

      <h2>تاریخ امتحان و آمادگی</h2>
      <input type="date" value={examDate} onChange={e => setExamDate(e.target.value)} />
      <button onClick={enroll}>ذخیره</button>
      {progress && <ul>
        <li>روز مانده تا امتحان: {progress.days_left ?? "—"}</li>
        <li>کارت‌های مرور امروز: {progress.due_cards}</li>
        <li>آمادگی امروز: {pct(progress.readiness_today)}</li>
        <li>آمادگی در روز امتحان: {pct(progress.readiness_on_exam_day)}</li>
        <li>مباحث ضعیف: {progress.weak_topics.map((t: any) => `${t.topic} (${pct(t.accuracy)})`).join("، ") || "—"}</li>
      </ul>}

      <h2>نقشه مباحث پرتکرار</h2>
      {map && <>
        <p>{map.total_questions} سؤال از {map.terms.length} ترم، نرخ تکرار: {pct(map.repetition_rate)}</p>
        <table border={1} cellPadding={4}><thead><tr><th>مبحث</th><th>فصل</th><th>تعداد سؤال</th><th>حضور در ترم‌ها</th></tr></thead>
          <tbody>{map.topics.map((t: any, i: number) => (
            <tr key={i}><td>{t.title}</td><td>{t.chapter}</td><td>{t.question_count}</td>
              <td><progress value={t.share_of_terms} max={1} /> {pct(t.share_of_terms)}</td></tr>))}</tbody></table>
      </>}

      <h2>بانک سؤال</h2>
      <select value={topicId} onChange={e => setTopicId(e.target.value)}>
        <option value="">همه مباحث</option>{topics.map(t => <option key={t.id} value={t.id}>{t.title}</option>)}
      </select>{" "}
      <label><input type="checkbox" checked={repeatedOnly} onChange={e => setRepeatedOnly(e.target.checked)} /> فقط تکراری‌ها</label>
      <ol>{questions.map(q => (
        <li key={q.id}>{q.text} <small>(ترم {q.term}{q.repeat_count > 1 ? `، در ${q.repeat_count} ترم آمده` : ""})</small></li>))}</ol>
    </main>
  );
}

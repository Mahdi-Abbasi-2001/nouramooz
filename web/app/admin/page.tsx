"use client";
import { useCallback, useEffect, useState } from "react";
import { API_BASE, api, getToken } from "@/lib/api";

function PageImage({ pageId }: { pageId: number }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    let url = "";
    fetch(`${API_BASE}/admin/pages/${pageId}/image`, { headers: { Authorization: `Bearer ${getToken()}` } })
      .then(r => r.blob()).then(b => { url = URL.createObjectURL(b); setSrc(url); });
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [pageId]);
  return src ? <img src={src} alt="صفحه اصلی" style={{ maxWidth: "100%", border: "1px solid #ccc" }} /> : null;
}

function QuestionEditor({ q, topics, onDone }: { q: any; topics: any[]; onDone: () => void }) {
  const [text, setText] = useState(q.text);
  const [options, setOptions] = useState<string[]>(q.options);
  const [correct, setCorrect] = useState<number | null>(q.correct_index);
  const [topic, setTopic] = useState<number | null>(q.topic_id);
  const [err, setErr] = useState("");
  async function save(status: string) {
    setErr("");
    try {
      await api(`/admin/questions/${q.id}`, { method: "PATCH", body: { text, options, correct_index: correct, topic_id: topic, status } });
      onDone();
    } catch (e: any) { setErr(e.message); }
  }
  return (
    <div style={{ border: "1px solid #999", margin: "8px 0", padding: 8 }}>
      <small>سؤال #{q.id} · ترم {q.term} · اطمینان {Math.round(q.confidence * 100)}٪{q.repeat_group_id ? " · تکراری" : ""}</small>
      <div style={{ display: "flex", gap: 8 }}>
        <div style={{ flex: 1 }}>
          <textarea style={{ width: "100%" }} rows={3} value={text} onChange={e => setText(e.target.value)} />
          {options.map((o, i) => (
            <div key={i}><input type="radio" checked={correct === i} onChange={() => setCorrect(i)} />
              <input style={{ width: "80%" }} value={o} onChange={e => setOptions(options.map((x, k) => k === i ? e.target.value : x))} /></div>))}
          <select value={topic ?? ""} onChange={e => setTopic(e.target.value ? Number(e.target.value) : null)}>
            <option value="">بدون مبحث</option>{topics.map(t => <option key={t.id} value={t.id}>{t.title}</option>)}
          </select>
          <div>
            <button onClick={() => save("approved")}>تأیید</button>{" "}
            <button onClick={() => save("rejected")}>رد</button>{" "}
            <button onClick={() => save("pending")}>فقط ذخیره</button>
          </div>
          {err && <p style={{ color: "red" }}>{err}</p>}
        </div>
        {q.page_id && <div style={{ flex: 1 }}><PageImage pageId={q.page_id} /></div>}
      </div>
    </div>
  );
}

export default function Admin() {
  const [stats, setStats] = useState<any>(null);
  const [courses, setCourses] = useState<any[]>([]);
  const [courseId, setCourseId] = useState("");
  const [topics, setTopics] = useState<any[]>([]);
  const [papers, setPapers] = useState<any[]>([]);
  const [queue, setQueue] = useState<any[]>([]);
  const [msg, setMsg] = useState("");
  const [newCourse, setNewCourse] = useState({ code: "", title: "" });
  const [newTopic, setNewTopic] = useState({ title: "", chapter: "" });
  const [forbidden, setForbidden] = useState(false);

  const load = useCallback(async () => {
    try {
      setStats(await api("/admin/stats"));
      setCourses(await api("/courses"));
      setPapers(await api("/admin/papers"));
      const q = courseId ? `&course_id=${courseId}` : "";
      setQueue(await api(`/admin/questions?status=pending${q}`));
      if (courseId) setTopics(await api(`/courses/${courseId}/topics`));
    } catch (e: any) { if (/admin/i.test(e.message)) setForbidden(true); }
  }, [courseId]);
  useEffect(() => { load(); }, [load]);

  async function run(fn: () => Promise<any>, ok: string) {
    try { await fn(); setMsg(ok); load(); } catch (e: any) { setMsg(e.message); }
  }
  async function upload(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    if (!form.get("course_id")) form.delete("course_id");
    run(() => api("/admin/papers", { form }), "فایل بارگذاری شد و در صف پردازش است");
    e.currentTarget.reset();
  }
  if (forbidden) return <main><p>این بخش فقط برای مدیران است.</p></main>;

  return (
    <main>
      <h1>مدیریت</h1>
      {msg && <p><b>{msg}</b></p>}

      <h2>آمار (شواهد برای گزارش جشنواره)</h2>
      {stats && <ul>
        <li>کاربران: {stats.users} · فعال در ۷ روز اخیر: {stats.active_last_7_days} · بازگشتی: {stats.returning_users}</li>
        <li>آزمون‌های تمام‌شده: {stats.mock_exams_finished} · پاسخ‌های ثبت‌شده: {stats.answers_given} · گزارش‌های باز: {stats.open_reports}</li>
        {stats.courses.map((c: any, i: number) => <li key={i}>{c.course}: {c.approved_questions} سؤال، {c.terms} ترم، نرخ تکرار {Math.round(c.repetition_rate * 100)}٪</li>)}
      </ul>}

      <h2>درس‌ها و مباحث</h2>
      <input placeholder="کد درس" value={newCourse.code} onChange={e => setNewCourse({ ...newCourse, code: e.target.value })} />
      <input placeholder="عنوان" value={newCourse.title} onChange={e => setNewCourse({ ...newCourse, title: e.target.value })} />
      <button onClick={() => run(() => api("/admin/courses", { body: newCourse }), "درس ساخته شد")}>افزودن درس</button>
      <p>درس انتخاب‌شده: <select value={courseId} onChange={e => setCourseId(e.target.value)}>
        <option value="">— همه —</option>{courses.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select></p>
      {courseId && <>
        <p>مباحث: {topics.map(t => t.title).join("، ") || "—"}</p>
        <input placeholder="مبحث جدید" value={newTopic.title} onChange={e => setNewTopic({ ...newTopic, title: e.target.value })} />
        <input placeholder="فصل" value={newTopic.chapter} onChange={e => setNewTopic({ ...newTopic, chapter: e.target.value })} />
        <button onClick={() => run(() => api(`/admin/courses/${courseId}/topics`, { body: newTopic }), "مبحث اضافه شد")}>افزودن مبحث</button>
        <p>
          <button onClick={() => run(() => api(`/admin/courses/${courseId}/finalize`, { method: "POST" }), "گروه‌بندی سؤال‌های تکراری به‌روز شد")}>به‌روزرسانی گروه‌بندی تکراری‌ها</button>{" "}
          <button onClick={() => run(() => api(`/admin/courses/${courseId}/explanations`, { method: "POST" }), "تولید توضیحات در صف است")}>تولید پیش‌نویس توضیحات</button>
        </p></>}

      <h2>بارگذاری نمونه سوال</h2>
      <form onSubmit={upload}>
        <input type="file" name="file" accept=".pdf,.png,.jpg,.jpeg" required />
        <select name="course_id" defaultValue=""><option value="">درس را خودکار تشخیص بده</option>
          {courses.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select>
        <input name="term" placeholder="ترم (مثلاً 14021)" /> <input name="source" placeholder="منبع" />
        <button>بارگذاری</button>
      </form>
      <ul>{papers.map(p => <li key={p.id}>#{p.id} ترم {p.term || "؟"} — {p.status}{p.error ? ` (${p.error})` : ""}{" "}
        {p.status === "failed" && <button onClick={() => run(() => api(`/admin/papers/${p.id}/reprocess`, { method: "POST" }), "دوباره در صف قرار گرفت")}>تلاش مجدد</button>}</li>)}</ul>

      <h2>بازبینی سؤال‌ها ({queue.length} در انتظار، کم‌اطمینان‌ترین‌ها اول)</h2>
      {queue.map(q => <QuestionEditor key={q.id} q={q} topics={topics} onDone={load} />)}
    </main>
  );
}

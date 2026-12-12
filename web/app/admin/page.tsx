"use client";
import { useCallback, useEffect, useState } from "react";
import { API_BASE, api, getToken } from "@/lib/api";
import { ErrorState, Loading, StateBlock, useLoad } from "@/components/ui";
import { fa, pct } from "@/lib/format";
import Bank from "./bank";
import Teachers from "./teachers";
import AdminTickets from "./tickets";

const TABS = { stats: "آمار", courses: "درس‌ها و مباحث", papers: "نمونه سوال‌ها", review: "بازبینی سؤال", bank: "بانک سؤال", teachers: "اساتید", tickets: "درخواست‌ها", explanations: "توضیحات", reports: "گزارش‌ها" } as const;
type Tab = keyof typeof TABS;
const STATUS: Record<string, [string, string]> = {
  uploaded: ["در صف", ""], processing: ["در حال پردازش", ""], parsed: ["خوانده شد", "ok"], failed: ["ناموفق", "no"], submitted: ["ارسال دانشجو", ""],
};

/** Run an action, show its outcome, then reload the section. */
function useAction(reload: () => void) {
  const [msg, setMsg] = useState("");
  async function run(fn: () => Promise<unknown>, ok: string) {
    setMsg("");
    try { await fn(); setMsg(ok); reload(); } catch (e: any) { setMsg(e.message); }
  }
  return { msg, run };
}
const Msg = ({ text }: { text: string }) => (text ? <p role="status"><b>{text}</b></p> : null);
function Guard({ load, children }: { load: { data: any; error: string; reload: () => void }; children: (d: any) => React.ReactNode }) {
  if (load.error) return <ErrorState error={load.error} retry={load.reload} />;
  return load.data ? <>{children(load.data)}</> : <Loading />;
}

function Stats() {
  const load = useLoad(() => api("/admin/stats"), []);
  return <Guard load={load}>{s => <>
    <div className="kpis">
      {[[s.users, "کاربر"], [s.active_last_7_days, "فعال در ۷ روز"], [s.returning_users, "کاربر بازگشتی"], [s.mock_exams_finished, "آزمون تمام‌شده"], [s.answers_given, "پاسخ ثبت‌شده"], [s.open_reports, "گزارش باز"]]
        .map(([v, l]) => <div className="card" key={l as string}><b>{fa(v)}</b><span className="muted">{l}</span></div>)}
    </div>
    <div className="card table"><table><thead><tr><th>درس</th><th>سؤال</th><th>ترم</th><th>نرخ تکرار</th></tr></thead>
      <tbody>{s.courses.map((c: any) => <tr key={c.course}><td>{c.course}</td><td>{fa(c.approved_questions)}</td><td>{fa(c.terms)}</td><td>{pct(c.repetition_rate)}</td></tr>)}</tbody></table></div>
  </>}</Guard>;
}

function Courses() {
  const load = useLoad<any[]>(async () => {
    const cs = await api("/courses");
    return Promise.all(cs.map(async (c: any) => ({ ...c, topics: await api(`/courses/${c.id}/topics`) })));
  }, []);
  const { msg, run } = useAction(load.reload);
  const [course, setCourse] = useState({ code: "", title: "" });
  return <>
    <form className="card" onSubmit={e => { e.preventDefault(); run(() => api("/admin/courses", { body: course }), "درس ساخته شد"); setCourse({ code: "", title: "" }); }}>
      <div className="row inline">
        <input placeholder="کد درس" aria-label="کد درس" value={course.code} onChange={e => setCourse({ ...course, code: e.target.value })} required />
        <input placeholder="عنوان" aria-label="عنوان" value={course.title} onChange={e => setCourse({ ...course, title: e.target.value })} required />
        <button className="btn">افزودن درس</button>
      </div>
    </form>
    <Msg text={msg} />
    <Guard load={load}>{courses => courses.map((c: any) => (
      <div className="card" key={c.id}>
        <div className="row"><h2>{c.title}</h2><span className="pill">{fa(c.question_count)} سؤال</span></div>
        <div className="chips">{c.topics.map((t: any) => <span className="pill" key={t.id}>{t.chapter ? `${t.chapter} · ` : ""}{t.title}</span>)}</div>
        <form className="row inline" onSubmit={e => {
          e.preventDefault(); const f = e.currentTarget; const d = new FormData(f);
          run(() => api(`/admin/courses/${c.id}/topics`, { body: { title: d.get("title"), chapter: d.get("chapter") } }), "مبحث اضافه شد"); f.reset();
        }}>
          <input name="title" placeholder="مبحث جدید" aria-label="مبحث جدید" required /><input name="chapter" placeholder="فصل" aria-label="فصل" /><button className="btn ghost small">افزودن مبحث</button>
        </form>
        <div className="row">
          <button className="btn ghost small" onClick={() => run(() => api(`/admin/courses/${c.id}/finalize`, { method: "POST" }), "گروه‌بندی تکراری‌ها به‌روز شد")}>به‌روزرسانی گروه‌بندی تکراری‌ها</button>
          <button className="btn ghost small" onClick={() => run(() => api(`/admin/courses/${c.id}/explanations`, { method: "POST" }), "تولید توضیحات در صف است")}>تولید پیش‌نویس توضیحات</button>
        </div>
      </div>))}</Guard>
  </>;
}

function Papers() {
  const load = useLoad(async () => ({ papers: await api("/admin/papers"), courses: await api("/courses") }), []);
  const { msg, run } = useAction(load.reload);
  function upload(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = e.currentTarget, form = new FormData(f);
    if (!form.get("course_id")) form.delete("course_id");
    run(() => api("/admin/papers", { form }), "فایل بارگذاری شد"); f.reset();
  }
  return <Guard load={load}>{d => <>
    <form className="card" onSubmit={upload}>
      <input type="file" name="file" accept=".pdf,.png,.jpg,.jpeg" aria-label="فایل نمونه سوال" required />
      <div className="row inline">
        <select name="course_id" aria-label="درس" defaultValue=""><option value="">درس را خودکار تشخیص بده</option>{d.courses.map((c: any) => <option key={c.id} value={c.id}>{c.title}</option>)}</select>
        <input name="term" placeholder="ترم" aria-label="ترم" /><input name="source" placeholder="منبع" aria-label="منبع" /><button className="btn">بارگذاری</button>
      </div>
    </form>
    <Msg text={msg} />
    <div className="card table"><table><thead><tr><th>شماره</th><th>ترم</th><th>وضعیت</th><th></th></tr></thead><tbody>
      {d.papers.map((p: any) => { const [label, tone] = STATUS[p.status] || [p.status, ""]; return (
        <tr key={p.id}><td>{fa(p.id)}</td><td>{p.term ? fa(p.term) : "—"}</td>
          <td><span className={`pill ${tone}`}>{label}</span>{p.error && <div className="muted">{p.error}</div>}</td>
          <td>{(p.status === "failed" || p.status === "submitted") && <button className="btn ghost small" onClick={() => run(() => api(`/admin/papers/${p.id}/reprocess`, { method: "POST" }), "در صف پردازش قرار گرفت")}>پردازش کن</button>}</td></tr>); })}
    </tbody></table></div>
  </>}</Guard>;
}

function PageImage({ pageId }: { pageId: number }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    let url = "";
    fetch(`${API_BASE}/admin/pages/${pageId}/image`, { headers: { Authorization: `Bearer ${getToken()}` } })
      .then(r => (r.ok ? r.blob() : Promise.reject())).then(b => { url = URL.createObjectURL(b); setSrc(url); }).catch(() => setSrc(""));
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [pageId]);
  return src ? <img className="scan" src={src} alt="صفحه اصلی" /> : <p className="muted">تصویر صفحه در دسترس نیست.</p>;
}

function Editor({ q, topics, onDone }: { q: any; topics: any[]; onDone: () => void }) {
  const [text, setText] = useState<string>(q.text);
  const [options, setOptions] = useState<string[]>(q.options);
  const [correct, setCorrect] = useState<number | null>(q.correct_index);
  const [topic, setTopic] = useState<number | null>(q.topic_id);
  const [err, setErr] = useState("");
  const save = useCallback(async (status: string) => {
    setErr("");
    try { await api(`/admin/questions/${q.id}`, { method: "PATCH", body: { text, options, correct_index: correct, topic_id: topic, status } }); onDone(); }
    catch (e: any) { setErr(e.message); }
  }, [q.id, text, options, correct, topic, onDone]);
  // Keyboard: 1-4 marks the correct option, Enter approves (only when not typing in a field).
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if ((e.target as HTMLElement).closest("input, textarea, select, button, a")) return;
      if (/^[1-4]$/.test(e.key)) setCorrect(Number(e.key) - 1);
      if (e.key === "Enter") save("approved");
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [save]);
  return <>
    <div className="stack"><span className="muted">صفحه اصلی{q.term ? ` · ترم ${fa(q.term)}` : ""}</span>{q.page_id ? <PageImage pageId={q.page_id} /> : <p className="muted">صفحه مشخص نیست.</p>}</div>
    <div className="card">
      <div className="row"><b>متن سؤال</b><span className="pill">اطمینان {pct(q.confidence)}</span></div>
      {q.page_id && <p className="muted">متن و پاسخ درست را با تصویر صفحه مقایسه کن؛ خواندن رقم‌های فارسی خطا دارد.</p>}
      <textarea rows={3} dir="auto" aria-label="متن سؤال" value={text} onChange={e => setText(e.target.value)} />
      {options.map((o, i) => (
        <div className="row" style={{ flexWrap: "nowrap" }} key={i}>
          <input type="radio" style={{ width: 20 }} aria-label={`گزینه ${i + 1} درست است`} checked={correct === i} onChange={() => setCorrect(i)} />
          <input dir="auto" aria-label={`گزینه ${i + 1}`} value={o} onChange={e => setOptions(options.map((x, k) => (k === i ? e.target.value : x)))} />
        </div>))}
      <select aria-label="مبحث" value={topic ?? ""} onChange={e => setTopic(e.target.value ? Number(e.target.value) : null)}>
        <option value="">بدون مبحث</option>{topics.map(t => <option key={t.id} value={t.id}>{t.title}</option>)}
      </select>
      <div className="row"><button className="btn" onClick={() => save("approved")}>تأیید (Enter)</button><button className="btn ghost" onClick={() => save("pending")}>ذخیره</button><button className="btn ghost" onClick={() => save("rejected")}>رد</button></div>
      {err && <p className="error" role="alert">{err}</p>}
    </div>
  </>;
}

function ReviewQueue() {
  const load = useLoad<any[]>(() => api("/admin/questions?status=pending&limit=50"), []);
  const [selected, setSelected] = useState<number | null>(null);
  const q = load.data?.find(x => x.id === selected) || load.data?.[0];
  const topics = useLoad<any[]>(() => (q?.course_id ? api(`/courses/${q.course_id}/topics`) : Promise.resolve([])), [q?.course_id]);
  return <Guard load={load}>{queue => !q ? <StateBlock icon="✓" title="سؤالی در انتظار بازبینی نیست" /> :
    <div className="review">
      <div className="stack">
        <span className="muted">کم‌اطمینان‌ترین‌ها اول</span>
        <div className="qlist">{queue.map((x: any) => <button key={x.id} className={x.id === q.id ? "on" : ""} onClick={() => setSelected(x.id)}><span>سؤال {fa(x.number ?? x.id)}</span><b>{pct(x.confidence)}</b></button>)}</div>
      </div>
      <Editor key={q.id} q={q} topics={topics.data || []} onDone={() => { setSelected(null); load.reload(); }} />
    </div>}</Guard>;
}

function Explanations() {
  const load = useLoad<any[]>(() => api("/admin/explanations?status=draft"), []);
  const { msg, run } = useAction(load.reload);
  const [edits, setEdits] = useState<Record<number, string>>({});
  const set = (id: number, status: string, text: string) =>
    run(() => api(`/admin/explanations/${id}?${new URLSearchParams({ status, text })}`, { method: "PATCH" }), status === "approved" ? "تأیید شد" : "علامت‌گذاری شد");
  return <>
    <Msg text={msg} />
    <Guard load={load}>{list => list.length === 0 ? <StateBlock icon="✓" title="پیش‌نویسی برای بازبینی نیست" /> : list.map((e: any) => (
      <div className="card" key={e.question_id}>
        <div className="q"><bdi>{e.question_text}</bdi></div>
        <span className="muted">پاسخ درست: <bdi>{e.options[e.correct_index]}</bdi></span>
        <textarea rows={3} aria-label="توضیح" value={edits[e.question_id] ?? e.text} onChange={ev => setEdits({ ...edits, [e.question_id]: ev.target.value })} />
        <div className="row">
          {e.citation ? <span className="pill">{e.citation}</span> : <span className="pill no">بدون ارجاع به کتاب</span>}
          <span className="row">
            <button className="btn small" onClick={() => set(e.question_id, "approved", edits[e.question_id] ?? e.text)}>تأیید</button>
            <button className="btn ghost small" onClick={() => set(e.question_id, "flagged", edits[e.question_id] ?? e.text)}>علامت‌گذاری</button>
          </span>
        </div>
      </div>))}</Guard>
  </>;
}

function Reports() {
  const load = useLoad<any[]>(() => api("/admin/reports"), []);
  const { msg, run } = useAction(load.reload);
  return <>
    <Msg text={msg} />
    <Guard load={load}>{list => list.length === 0 ? <StateBlock icon="✓" title="گزارش بازی نیست" /> :
      <div className="card table"><table><thead><tr><th>سؤال</th><th>دلیل</th><th></th></tr></thead><tbody>
        {list.map((r: any) => <tr key={r.id}><td><bdi>{r.question_text}</bdi></td><td>{r.reason}</td>
          <td><button className="btn ghost small" onClick={() => run(() => api(`/admin/reports/${r.id}/resolve`, { method: "POST" }), "بسته شد")}>بررسی شد</button></td></tr>)}
      </tbody></table></div>}</Guard>
  </>;
}

const SECTIONS: Record<Tab, () => React.JSX.Element> = { stats: Stats, courses: Courses, papers: Papers, review: ReviewQueue, bank: Bank, teachers: Teachers, tickets: AdminTickets, explanations: Explanations, reports: Reports };

export default function Admin() {
  const [tab, setTab] = useState<Tab>("stats");
  const me = useLoad(() => api("/auth/me"), []);
  useEffect(() => {
    const read = () => { const h = location.hash.slice(1); if (h in TABS) setTab(h as Tab); };
    read(); window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);
  if (me.error) return <main><ErrorState error={me.error} retry={me.reload} /></main>;
  if (!me.data) return <main><Loading /></main>;
  if (!me.data.is_admin) return <main><StateBlock icon="!" title="این بخش فقط برای مدیران است" /></main>;
  const Section = SECTIONS[tab];
  return (
    <main>
      <div className="admin">
        <div className="side">{(Object.keys(TABS) as Tab[]).map(k => <button key={k} className={tab === k ? "on" : ""} onClick={() => { location.hash = k; setTab(k); }}>{TABS[k]}</button>)}</div>
        <div className="stack"><h1>{TABS[tab]}</h1><Section /></div>
      </div>
    </main>
  );
}

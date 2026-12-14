"use client";
import { useCallback, useEffect, useState } from "react";
import { API_BASE, api, getToken } from "@/lib/api";
import { ErrorState, Loading, StateBlock, useLoad } from "@/components/ui";
import { fa, pct } from "@/lib/format";
import Bank from "./bank";
import Jobs from "./jobs";
import Textbook from "./textbook";
import AdminEssays from "./essays";
import Research from "./research";
import Lessons from "./lessons";
import Teachers from "./teachers";
import AdminTickets from "./tickets";

const TABS = { stats: "نمای کلی", bank: "درس‌ها و بانک سؤال", jobs: "کارهای پردازش", courses: "مباحث درس‌ها", review: "بازبینی سؤال", teachers: "اساتید", tickets: "درخواست‌ها", lessons: "درس‌نامه‌ها", explanations: "توضیحات", reports: "گزارش‌ها", coach: "مربی هوشمند", book: "کتاب درسی", essays: "سؤال تشریحی", research: "آمار و گزارش" } as const;
type Tab = keyof typeof TABS;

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

/** Everything waiting for an admin, most urgent first. */
function Waiting({ todo }: { todo: any }) {
  const items: [number, string, string, string][] = [
    [todo.tickets, "درخواست باز", "tickets", "استاد یا دانشجو منتظر جواب است"],
    [todo.reports, "گزارش خطا", "reports", "دانشجویی در سؤالی اشتباه دیده است"],
    [todo.failed_jobs, "پردازش ناموفق", "jobs", "جزوه‌ای خوانده نشد"],
    ...todo.pending.map((p: any): [number, string, string, string] => [p.count, `سؤال در انتظار: ${p.course}`, `bank-${p.course_id}`, "تا تأیید نشود دانشجو نمی‌بیند"]),
    [todo.lessons, "درس‌نامه پیش‌نویس", "lessons", "تا منتشر نشود دانشجو نمی‌بیند"],
    [todo.posts, "پیام گزارش‌شده", "reports", "کسی آن را نامناسب دانسته است"],
    [todo.explanations, "توضیح پیش‌نویس", "explanations", "آماده بازبینی"],
    [todo.key_votes, "سؤال با کلید پیشنهادی", "reports", "دانشجویان رأی داده‌اند، تصمیم با توست"],
    [todo.feedback, "بازخورد تازه", "reports", "کسی نظرش را فرستاده است"],
  ];
  const open = items.filter(i => i[0] > 0);
  return (
    <section className="card today-plan">
      <h2>این‌ها منتظر تو هستند</h2>
      {todo.running_jobs > 0 && <a href="#jobs">{fa(todo.running_jobs)} پردازش در حال انجام است ←</a>}
      {open.length === 0 ? <span className="muted">کاری در انتظار نیست.</span> : open.map(([count, label, tab, why]) => (
        <div className="plan-item" key={label}><div className="row"><span><b>{fa(count)} {label}</b> <span className="muted">{why}</span></span><a className="btn ghost small" href={`#${tab}`}>رسیدگی</a></div></div>))}
    </section>
  );
}

function Stats() {
  const load = useLoad(() => api("/admin/stats"), []);
  return <Guard load={load}>{s => <>
    <Waiting todo={s.todo} />
    <div className="kpis">
      {[[s.users, "کاربر"], [s.active_last_7_days, "فعال در ۷ روز"], [s.returning_users, "کاربر بازگشتی"], [s.mock_exams_finished, "آزمون تمام‌شده"], [s.answers_given, "پاسخ ثبت‌شده"], [s.open_reports, "گزارش باز"]]
        .map(([v, l]) => <div className="card" key={l as string}><b>{fa(v)}</b><span className="muted">{l}</span></div>)}
    </div>
    <div className="card table"><h2>درس‌ها</h2><table><thead><tr><th>درس</th><th>سؤال</th><th>ترم</th><th>نرخ تکرار</th></tr></thead>
      <tbody>{s.courses.map((c: any) => <tr key={c.course}><td>{c.course}</td><td>{fa(c.approved_questions)}</td><td>{fa(c.terms)}</td><td>{pct(c.repetition_rate)}</td></tr>)}</tbody></table></div>
  </>}</Guard>;
}

/** Navigation, in the same side column the other dashboards use. */
const GROUPS: [string, Tab[]][] = [
  ["", ["stats", "research"]],
  ["محتوا", ["bank", "essays", "book", "jobs", "courses", "review", "lessons", "explanations", "coach"]],
  ["کاربران", ["teachers", "tickets", "reports"]],
];

function TopicRow({ topic, run }: { topic: any; run: (action: () => Promise<any>, done: string) => unknown }) {
  const [title, setTitle] = useState<string>(topic.title);
  const [confirm, setConfirm] = useState(false);
  return (
    <form className="row inline" onSubmit={e => { e.preventDefault(); run(() => api(`/admin/topics/${topic.id}`, { method: "PATCH", body: { title } }), "نام مبحث ذخیره شد"); }}>
      <input value={title} onChange={e => setTitle(e.target.value)} aria-label="نام مبحث" required />
      <button className="btn ghost small" disabled={title === topic.title}>ذخیره</button>
      <button type="button" className="btn ghost small" onClick={() => confirm ? run(() => api(`/admin/topics/${topic.id}`, { method: "DELETE" }), "مبحث حذف شد؛ سؤال‌هایش ماندند") : setConfirm(true)}>{confirm ? "مطمئنی؟" : "حذف"}</button>
    </form>
  );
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
        <div className="stack">{c.topics.map((t: any) => <TopicRow key={t.id} topic={t} run={run} />)}</div>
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
  const [options, setOptions] = useState<string[]>(() => [0, 1, 2, 3].map(i => q.options[i] ?? "")); // some were read with no options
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

function ReportedPosts() {
  const load = useLoad<any[]>(() => api("/admin/posts"), []);
  const { msg, run } = useAction(load.reload);
  return <section className="card">
    <h2>پیام‌های گزارش‌شده</h2>
    <Msg text={msg} />
    <Guard load={load}>{list => list.length === 0 ? <span className="muted">پیامی گزارش نشده است.</span> : list.map((p: any) => (
      <div className="plan-item" key={p.id}>
        <bdi>{p.text}</bdi>
        <span className="muted">{p.name} · {fa(p.reports)} گزارش{p.hidden ? " · فعلاً پنهان" : ""}</span>
        <div className="row" style={{ justifyContent: "flex-start" }}>
          <button className="btn ghost small" onClick={() => run(() => api(`/admin/posts/${p.id}?hidden=false`, { method: "PATCH" }), "نگه داشته شد")}>مشکلی ندارد</button>
          <button className="btn small" onClick={() => run(() => api(`/admin/posts/${p.id}?hidden=true`, { method: "PATCH" }), "پنهان شد")}>پنهان شود</button>
        </div>
      </div>))}</Guard>
  </section>;
}

const RUN_STATUS: Record<string, string> = { ok: "اعمال شد", failed: "ناموفق؛ برنامه قاعده‌ای ماند", running: "در حال اجرا", unused: "اعمال نشد؛ دانشجو شروع کرده بود" };

function CoachRuns() {
  const load = useLoad(() => api("/admin/coach-runs"), []);
  const share = (r: any) => (r.items ? `${fa(Math.round((100 * r.done) / r.items))}٪ از ${fa(r.items)} مورد` : "هنوز داده‌ای نیست");
  return <section className="card">
    <h2>تصمیم‌های مربی هوشمند</h2>
    <Guard load={load}>{d => <>
      <span className="muted">انجام‌شده در سی روز گذشته · مربی: {share(d.completion.agent)} · برنامه قاعده‌ای: {share(d.completion.rules)}</span>
      {d.runs.length === 0 ? <span className="muted">هنوز اجرایی ثبت نشده است.</span> : d.runs.map((r: any) => (
        <details className="plan-item" key={r.id}>
          <summary>{r.course} · دانشجوی {fa(r.student)} · <span className="muted">{RUN_STATUS[r.status] ?? r.status}</span></summary>
          {r.note && <p><bdi>{r.note}</bdi></p>}
          <pre dir="ltr" style={{ whiteSpace: "pre-wrap", fontSize: 12 }}>{r.trace.map((t: any) => JSON.stringify(t)).join("\n")}</pre>
        </details>))}
    </>}</Guard>
  </section>;
}

function KeyVotes() {
  const load = useLoad<any[]>(() => api("/admin/key-votes"), []);
  const { msg, run } = useAction(load.reload);
  return <section className="card">
    <h2>کلیدهای پیشنهادی دانشجویان</h2>
    <Msg text={msg} />
    <Guard load={load}>{list => list.length === 0 ? <span className="muted">رأیی ثبت نشده است.</span> : list.map((q: any) => (
      <div className="plan-item" key={q.id}>
        <bdi>{q.text}</bdi><span className="muted">{q.course} · {fa(q.total)} رأی</span>
        {q.options.map((o: string, i: number) => <div className="row" key={i}><span>{fa(i + 1)}. <bdi>{o}</bdi> <span className="muted">({fa(q.counts[i])})</span></span>
          <button className="btn ghost small" onClick={() => run(() => api(`/admin/questions/${q.id}`, { method: "PATCH", body: { correct_index: i } }), "کلید ثبت شد")}>این کلید است</button></div>)}
      </div>))}</Guard>
  </section>;
}

function UserFeedback() {
  const load = useLoad<any[]>(() => api("/admin/feedback"), []);
  const { msg, run } = useAction(load.reload);
  return <section className="card">
    <h2>بازخورد کاربران</h2>
    <Msg text={msg} />
    <Guard load={load}>{list => list.length === 0 ? <span className="muted">هنوز بازخوردی نیست.</span> : list.map((f: any) => (
      <div className="plan-item" key={f.id}>
        <bdi style={{ whiteSpace: "pre-wrap" }}>{f.text}</bdi>
        <div className="row"><span className="muted">کاربر {fa(f.user)}</span>{f.resolved ? <span className="pill ok">دیده شد</span> : <button className="btn ghost small" onClick={() => run(() => api(`/admin/feedback/${f.id}/resolve`, { method: "POST" }), "ثبت شد")}>دیدم</button>}</div>
      </div>))}</Guard>
  </section>;
}

function ReportedContent() {
  const load = useLoad<any[]>(() => api("/admin/content"), []);
  const { msg, run } = useAction(load.reload);
  return <section className="card">
    <h2>یادداشت‌ها و پیام‌های گزارش‌شده</h2>
    <Msg text={msg} />
    <Guard load={load}>{list => list.length === 0 ? <span className="muted">چیزی گزارش نشده است.</span> : list.map((p: any) => (
      <div className="plan-item" key={`${p.kind}-${p.id}`}>
        <bdi style={{ whiteSpace: "pre-wrap" }}>{p.text}</bdi>
        <span className="muted">{p.kind === "note" ? "یادداشت" : "پیام گروه"} · {p.name} · {fa(p.reports)} گزارش{p.hidden ? " · فعلاً پنهان" : ""}</span>
        <div className="row" style={{ justifyContent: "flex-start" }}>
          <button className="btn ghost small" onClick={() => run(() => api(`/admin/content/${p.kind}/${p.id}?hidden=false`, { method: "PATCH" }), "نگه داشته شد")}>مشکلی ندارد</button>
          <button className="btn small" onClick={() => run(() => api(`/admin/content/${p.kind}/${p.id}?hidden=true`, { method: "PATCH" }), "پنهان شد")}>پنهان شود</button>
        </div>
      </div>))}</Guard>
  </section>;
}

function Reports() {
  const load = useLoad<any[]>(() => api("/admin/reports"), []);
  const { msg, run } = useAction(load.reload);
  return <>
    <ReportedPosts />
    <ReportedContent />
    <KeyVotes />
    <UserFeedback />
    <Msg text={msg} />
    <Guard load={load}>{list => list.length === 0 ? <StateBlock icon="✓" title="گزارش بازی درباره سؤال‌ها نیست" /> :
      <div className="card table"><table><thead><tr><th>سؤال</th><th>دلیل</th><th></th></tr></thead><tbody>
        {list.map((r: any) => <tr key={r.id}><td><bdi>{r.question_text}</bdi></td><td>{r.reason}</td>
          <td><button className="btn ghost small" onClick={() => run(() => api(`/admin/reports/${r.id}/resolve`, { method: "POST" }), "بسته شد")}>بررسی شد</button></td></tr>)}
      </tbody></table></div>}</Guard>
  </>;
}

const SECTIONS: Record<Tab, () => React.JSX.Element> = { stats: Stats, courses: Courses, review: ReviewQueue, bank: Bank, jobs: Jobs, lessons: Lessons, teachers: Teachers, tickets: AdminTickets, explanations: Explanations, reports: Reports, coach: CoachRuns, book: Textbook, essays: AdminEssays, research: Research };

export default function Admin() {
  const [tab, setTab] = useState<Tab>("stats");
  const me = useLoad(() => api("/auth/me"), []);
  useEffect(() => {
    const read = () => { const h = location.hash.slice(1).split("-")[0]; if (h in TABS) setTab(h as Tab); };
    read(); window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);
  if (me.error) return <main><ErrorState error={me.error} retry={me.reload} /></main>;
  if (!me.data) return <main><Loading /></main>;
  if (!me.data.is_admin) return <main><StateBlock icon="!" title="این بخش فقط برای مدیران است" /></main>;
  const Section = SECTIONS[tab];
  return (
    <main>
      <div className="stack">
        <h1>{TABS[tab]}</h1>
        <div className="cols admin side-first">
          <div className="stack"><Section /></div>
          <nav className="card side" aria-label="بخش‌های مدیریت">
            {GROUPS.map(([title, keys]) => <div className="group" key={title}>
              {title && <span className="muted">{title}</span>}
              {keys.map(k => <button key={k} className={tab === k ? "on" : ""} onClick={() => { location.hash = k; setTab(k); }}>{TABS[k]}</button>)}
            </div>)}
          </nav>
        </div>
      </div>
    </main>
  );
}

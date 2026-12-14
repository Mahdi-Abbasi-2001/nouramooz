"use client";
import { use, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, Loading, StateBlock, useLoad } from "@/components/ui";
import { NoteForm, NoteList, Report } from "@/components/notes";
import { fa, utc } from "@/lib/format";

const time = (iso: string) => utc(iso).toLocaleTimeString("fa-IR", { hour: "2-digit", minute: "2-digit" });

export default function GroupPage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number(use(params).id);
  const { data: g, error, reload } = useLoad(() => api(`/groups/${id}`), [id]);
  const [text, setText] = useState("");
  const [msg, setMsg] = useState("");
  const [confirm, setConfirm] = useState<number | null>(null);
  const chat = useRef<HTMLDivElement>(null);
  const count = g?.messages.length;
  useEffect(() => { chat.current?.scrollTo({ top: chat.current.scrollHeight }); }, [count]);
  useEffect(() => { // new messages show up without a refresh, while the tab is in front
    const t = setInterval(() => { if (!document.hidden && !document.documentElement.dataset.lite) reload(); }, 10000);
    return () => clearInterval(t);
  }, [reload]);
  // a failed background refresh keeps the page; losing access still replaces it
  if (error && (!g || /not found/i.test(error))) return <main>{/not found/i.test(error) ? <StateBlock icon="?" title="این گروه در دسترس نیست"><a className="btn" href="/groups">گروه‌ها</a></StateBlock> : <ErrorState error={error} retry={reload} />}</main>;
  if (!g) return <main><Loading /></main>;
  async function send(e: React.FormEvent) {
    e.preventDefault(); setMsg("");
    try { await api(`/groups/${id}/messages`, { body: { text } }); setText(""); await reload(); } catch (err: any) { setMsg(err.message); }
  }
  async function remove(userId: number, me: boolean) {
    if (confirm !== userId) { setConfirm(userId); return; }
    await api(`/groups/${id}/members/${userId}`, { method: "DELETE" });
    if (me) location.href = "/groups"; else { setConfirm(null); reload(); }
  }
  return (
    <main>
      <div className="stack">
        <a href="/groups">→ گروه‌ها</a>
        <h1><bdi>{g.name}</bdi></h1>
        <span className="muted">{g.course}{g.about ? ` · ${g.about}` : ""}</span>
        <div className="cols today">
          <div className="stack">
            <section className="card">
              <h2>گفت‌وگو</h2>
              <div className="chat" ref={chat} aria-live="polite">
                {g.messages.length === 0 && <span className="muted">اولین پیام را بفرست.</span>}
                {g.messages.map((m: any) => (
                  <div key={m.id} className={`bubble ${m.mine ? "student" : "tutor"}`}>
                    {!m.mine && <b className="muted">{m.name} </b>}<bdi>{m.text}</bdi>
                    <div style={{ fontSize: 11, opacity: .75 }}>{time(m.created_at)} {!m.mine && <Report kind="message" id={m.id} />}</div>
                  </div>))}
              </div>
              <form className="row" style={{ flexWrap: "nowrap" }} onSubmit={send}>
                <input value={text} onChange={e => setText(e.target.value)} placeholder="پیام" aria-label="پیام" maxLength={1000} required />
                <button className="btn">ارسال</button>
              </form>
              {msg && <span className="error">{msg}</span>}
            </section>
            <section className="card">
              <h2>یادداشت‌های گروه</h2>
              <NoteList notes={g.notes} onChanged={reload} />
              {g.topics.length > 0 ? <NoteForm topics={g.topics} groupId={g.id} onSaved={reload} /> : <span className="muted">این درس هنوز مبحثی ندارد.</span>}
            </section>
          </div>
          <div className="stack">
            <section className="card">
              <h2>اعضا</h2>
              <span className="muted">سؤال‌های جواب‌داده‌شده در هفت روز گذشته</span>
              {g.members.map((m: any) => (
                <div className="plan-item" key={m.id}>
                  <div className="row"><span>{m.name} {m.owner && <span className="pill">سازنده</span>}</span><b>{fa(m.week)}</b></div>
                  {(m.me || g.owner) && <button className="linkbtn" onClick={() => remove(m.id, m.me)}>{confirm === m.id ? "مطمئنی؟ دوباره بزن" : m.me ? "خروج از گروه" : "حذف"}</button>}
                </div>))}
            </section>
            <section className="card">
              <b>دعوت</b>
              <span className="muted">این کد را برای هم‌کلاسی‌هایت بفرست</span>
              <h2 dir="ltr">{g.code}</h2>
            </section>
          </div>
        </div>
      </div>
    </main>
  );
}

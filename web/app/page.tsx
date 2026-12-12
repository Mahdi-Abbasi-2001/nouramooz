"use client";
import { useEffect, useState } from "react";
import { api, getToken, logout, setToken } from "@/lib/api";

export default function Home() {
  const [authed, setAuthed] = useState(false);
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [courses, setCourses] = useState<any[]>([]);

  useEffect(() => { if (getToken()) { setAuthed(true); api("/courses").then(setCourses).catch(() => {}); } }, []);

  async function requestOtp() {
    setError("");
    try { await api("/auth/request-otp", { body: { phone } }); setSent(true); } catch (e: any) { setError(e.message); }
  }
  async function verify() {
    setError("");
    try { const r = await api("/auth/verify", { body: { phone, code } }); setToken(r.token); location.reload(); }
    catch (e: any) { setError(e.message); }
  }

  if (!authed) return (
    <main>
      <h1>ورود به نورآموز</h1>
      <input placeholder="09123456789" value={phone} onChange={e => setPhone(e.target.value)} />
      <button onClick={requestOtp}>دریافت کد</button>
      {sent && <p><input placeholder="کد ۵ رقمی" value={code} onChange={e => setCode(e.target.value)} /><button onClick={verify}>ورود</button></p>}
      {error && <p style={{ color: "red" }}>{error}</p>}
    </main>
  );
  return (
    <main>
      <h1>درس‌های شما</h1>
      <ul>{courses.map(c => (
        <li key={c.id}><a href={`/courses/${c.id}`}>{c.title}</a> ({c.question_count} سؤال){c.enrolled ? " ✓" : ""}</li>
      ))}</ul>
      {courses.length === 0 && <p>هنوز درسی اضافه نشده است.</p>}
      <p><button onClick={logout}>خروج</button></p>
    </main>
  );
}

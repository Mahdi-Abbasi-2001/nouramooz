import { api } from "./api";

/** Create an exam and open it. The deadline is stored so a page refresh doesn't reset the timer. */
export async function startExam(courseId: number, kind: "mock" | "quick" | "practice", extra: object = {}) {
  const r = await api("/exams", { body: { course_id: courseId, kind, ...extra } });
  sessionStorage.setItem(`exam-${r.attempt_id}`, JSON.stringify({ ...r, deadline: Date.now() + r.minutes * 60000, chosen: {} }));
  location.href = `/exam/${r.attempt_id}`;
}

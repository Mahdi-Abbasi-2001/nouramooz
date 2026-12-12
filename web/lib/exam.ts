import { api } from "./api";

/** Store an exam the API just created and open it. The deadline survives a page refresh. */
export function openExam(r: any) {
  sessionStorage.setItem(`exam-${r.attempt_id}`, JSON.stringify({ ...r, deadline: Date.now() + r.minutes * 60000, chosen: {} }));
  location.href = `/exam/${r.attempt_id}`;
}

export async function startExam(courseId: number, kind: "mock" | "quick" | "practice", extra: object = {}) {
  openExam(await api("/exams", { body: { course_id: courseId, kind, ...extra } }));
}

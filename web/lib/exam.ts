import { api } from "./api";

/** Store an exam the API just created and open it. The deadline survives a page refresh. */
export function openExam(r: any) {
  // a resumed assignment says how long is left and what was already answered
  const seconds = r.seconds_left ?? r.minutes * 60;
  sessionStorage.setItem(`exam-${r.attempt_id}`, JSON.stringify({ ...r, deadline: Date.now() + seconds * 1000, chosen: r.chosen ?? {} }));
  location.href = `/exam/${r.attempt_id}`;
}

export async function startExam(courseId: number, kind: "mock" | "quick" | "practice", extra: object = {}) {
  openExam(await api("/exams", { body: { course_id: courseId, kind, ...extra } }));
}

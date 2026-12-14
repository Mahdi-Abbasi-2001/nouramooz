import { api } from "./api";

export type Pack = { id: number; title: string; saved: string; topics: any[]; questions: any[] };

export function savedPacks(): Pack[] {
  return Object.keys(localStorage).filter(k => k.startsWith("offline:")).map(k => JSON.parse(localStorage.getItem(k)!));
}

export const removePack = (id: number) => localStorage.removeItem(`offline:${id}`);

/** Save one course on this device, along with the offline page itself. */
export async function savePack(courseId: number) {
  const pack = await api(`/courses/${courseId}/offline`);
  localStorage.setItem(`offline:${courseId}`, JSON.stringify({ ...pack, saved: new Date().toISOString() }));
  if ("caches" in window) {
    const cache = await caches.open("nouramooz-v1");
    const page = await fetch("/offline");
    const assets = [...new Set((await page.clone().text()).match(/\/_next\/static\/[^"'\\\s)]+/g) ?? [])];
    await cache.put("/offline", page);
    await Promise.all(assets.map(a => cache.add(a).catch(() => {})));
  }
}

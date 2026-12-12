export const fa = (s: string | number) => String(s).replace(/\d/g, d => "۰۱۲۳۴۵۶۷۸۹"[Number(d)]);
export const pct = (x: number | null | undefined) => (x == null ? "—" : `${fa(Math.round(x * 100))}٪`);
export const clock = (s: number) => fa(`${Math.floor(Math.max(s, 0) / 60)}:${String(Math.max(s, 0) % 60).padStart(2, "0")}`);
/** The API may omit the timezone (SQLite); treat such timestamps as UTC. */
export const utc = (iso: string) => new Date(/(Z|[+-]\d\d:?\d\d)$/.test(iso) ? iso : `${iso}Z`);
export const faDate = (iso: string) => utc(iso).toLocaleDateString("fa-IR", { year: "numeric", month: "long", day: "numeric" });

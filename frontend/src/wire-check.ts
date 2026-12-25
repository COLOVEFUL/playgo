/** 生成的入站检查只判定原值。禁止把 null、非有限数或非法字符串转成数字。 */
type Test = (v: unknown) => boolean;
export const str = (min: number): Test => v => typeof v === "string" && v.trim().length >= min;
export const values = (...allowed: unknown[]): Test => v => allowed.includes(v);
export const num = (integer: boolean, lo: number, hi: number): Test => v =>
  typeof v === "number" && Number.isFinite(v) && (!integer || Number.isInteger(v)) && lo <= v && v <= hi;
export const list = (check: Test): Test => v => Array.isArray(v) && v.every(check);
export const one = (...tests: Test[]): Test => v => tests.some(test => test(v));
export const opt = (test: Test): Test => v => v === undefined || test(v);
export function object(fields: Record<string,Test>, values?: Test): Test {
  const entries = Object.entries(fields);
  return v => v != null && typeof v === "object" && !Array.isArray(v) &&
    entries.every(([k,check])=>check((v as Record<string,unknown>)[k])) &&
    (!values || Object.values(v).every(values));
}

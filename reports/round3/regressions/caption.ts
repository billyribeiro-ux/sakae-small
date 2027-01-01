export function trim(s:string,n:number):string {
  if (n <= 0) return ""
  const points = Array.from(s)
  if (points.length <= n) return s
  return points.slice(0, n - 1).join("") + "…"
}

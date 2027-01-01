export function move(v: string[], a: number, b: number): string[] {
  const result = v.slice()
  const inBounds = (i: number) => Number.isInteger(i) && i >= 0 && i < v.length
  if (!inBounds(a) || !inBounds(b) || a === b) return result
  const [item] = result.splice(a, 1)
  result.splice(b, 0, item)
  return result
}

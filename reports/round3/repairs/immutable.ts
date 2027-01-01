export const move = (v: number[][], idx: number, dx: number): number[][] => {
  const result = v.slice()
  if (Number.isInteger(idx) && idx >= 0 && idx < result.length) {
    const point = result[idx].slice()
    point[0] += dx
    result[idx] = point
  }
  return result
}

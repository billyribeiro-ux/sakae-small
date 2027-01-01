export function ticks(elapsed: number, step: number): number {
  return elapsed > 0 ? Math.floor(elapsed / step) : 0
}

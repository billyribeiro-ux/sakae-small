export function viewer(show: (s: string) => void) {
  let latest: object | undefined
  return async (read: Promise<string>) => {
    const ticket = {}
    latest = ticket
    let plate: string
    try {
      plate = await read
    } catch {
      return
    }
    if (ticket === latest) show(plate)
  }
}

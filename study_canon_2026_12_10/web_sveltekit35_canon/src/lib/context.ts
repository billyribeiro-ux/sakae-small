import { createContext } from "svelte";

export interface TelemetryTheme {
  readonly accent: string;
  readonly density: "compact" | "comfortable";
}

/** Svelte 5.60: `createContext<T>()` returns a 3-tuple `[get, set, has]`. */
export const [getTelemetryTheme, setTelemetryTheme, hasTelemetryTheme] =
  createContext<TelemetryTheme>();

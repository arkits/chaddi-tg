import type { MetadataPatch } from "@/lib/api-client";

export type Metadata = Record<string, unknown>;

/** JSON.stringify with sorted object keys, so equal values compare equal. */
export function stableStringify(value: unknown): string {
  return JSON.stringify(value, (_, v) =>
    v && typeof v === "object" && !Array.isArray(v)
      ? Object.fromEntries(
          Object.keys(v)
            .sort()
            .map((k) => [k, (v as Metadata)[k]])
        )
      : v
  );
}

export function isEqualValue(a: unknown, b: unknown): boolean {
  return stableStringify(a) === stableStringify(b);
}

/**
 * The top-level keys the user changed between `baseline` (what the editor
 * started from) and `draft`. Only these are sent, so keys the bot wrote since
 * the page loaded are left alone.
 */
export function computePatch(baseline: Metadata, draft: Metadata): MetadataPatch {
  const set: Metadata = {};
  const unset: string[] = [];

  for (const key of Object.keys(draft)) {
    if (!(key in baseline) || !isEqualValue(baseline[key], draft[key])) {
      set[key] = draft[key];
    }
  }
  for (const key of Object.keys(baseline)) {
    if (!(key in draft)) unset.push(key);
  }

  return { set, unset };
}

export function changedKeys(baseline: Metadata, draft: Metadata): Set<string> {
  const { set, unset } = computePatch(baseline, draft);
  return new Set([...Object.keys(set), ...unset]);
}

/**
 * The bot stores naive local timestamps from datetime.now().isoformat().
 * Returns the value for a <input type="datetime-local" step="1">.
 */
export function toDateTimeInput(value: unknown): string {
  return typeof value === "string" ? value.slice(0, 19) : "";
}

export function parseTimestamp(value: unknown): Date | null {
  if (typeof value === "number") return new Date(value * 1000);
  if (typeof value !== "string" || !value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function describeValue(value: unknown): string {
  if (value === null) return "null";
  if (Array.isArray(value)) return `${value.length} item${value.length === 1 ? "" : "s"}`;
  if (typeof value === "object") {
    const n = Object.keys(value as Metadata).length;
    return `${n} key${n === 1 ? "" : "s"}`;
  }
  const text = String(value);
  return text.length > 80 ? `${text.slice(0, 80)}…` : text;
}

/** Flattens the scoring config into [dotted.key, display value] rows, keeping the YAML's key order. */
export function flattenConfig(value: unknown, prefix = ""): Array<[string, string]> {
  if (value !== null && typeof value === "object" && !Array.isArray(value)) {
    return Object.entries(value as Record<string, unknown>).flatMap(([key, child]) =>
      flattenConfig(child, prefix ? `${prefix}.${key}` : key),
    );
  }
  const text = Array.isArray(value) ? value.map(String).join(", ") : String(value);
  return [[prefix, text]];
}

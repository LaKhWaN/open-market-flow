import type { FieldSpecOut } from "../../api/types";

export type Scalar = string | number | boolean;
export type Draft = Record<string, string | boolean>;
type Tree = Record<string, unknown>;

export function flatten(obj: Tree, prefix = ""): Record<string, Scalar> {
  const out: Record<string, Scalar> = {};
  for (const [key, value] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (value !== null && typeof value === "object" && !Array.isArray(value)) Object.assign(out, flatten(value as Tree, path));
    else if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") out[path] = value;
  }
  return out;
}

export function unflatten(flat: Record<string, Scalar>): Tree {
  const root: Tree = {};
  for (const [path, value] of Object.entries(flat)) {
    const parts = path.split(".");
    let node = root;
    for (const part of parts.slice(0, -1)) {
      if (typeof node[part] !== "object" || node[part] === null) node[part] = {};
      node = node[part] as Tree;
    }
    node[parts[parts.length - 1]] = value;
  }
  return root;
}

export function toDraft(config: Tree, fields: FieldSpecOut[]): Draft {
  const flat = flatten(config);
  const draft: Draft = {};
  for (const f of fields) {
    const value = flat[f.path];
    draft[f.path] = f.kind === "boolean" ? value === true : String(value ?? "");
  }
  return draft;
}

export function fromDraft(draft: Draft, fields: FieldSpecOut[], base: Tree): { config: Tree; errors: Record<string, string> } {
  const flat: Record<string, Scalar> = { ...flatten(base) };
  const errors: Record<string, string> = {};
  for (const f of fields) {
    const raw = draft[f.path];
    if (f.kind === "boolean") {
      flat[f.path] = raw === true;
      continue;
    }
    if (f.kind === "choice") {
      flat[f.path] = String(raw);
      continue;
    }
    const text = String(raw ?? "").trim();
    const value = Number(text);
    if (text === "" || !Number.isFinite(value)) {
      errors[f.path] = "Enter a number";
      continue;
    }
    if (f.kind === "integer" && !Number.isInteger(value)) {
      errors[f.path] = "Enter a whole number";
      continue;
    }
    flat[f.path] = value;
  }
  return { config: unflatten(flat), errors };
}

export function formatValue(value: Scalar | null | undefined): string {
  return value === null || value === undefined ? "—" : String(value);
}

export function boundsHint(f: FieldSpecOut): string {
  const parts: string[] = [];
  if (f.gt != null) parts.push(`> ${f.gt}`);
  if (f.ge != null) parts.push(`≥ ${f.ge}`);
  if (f.lt != null) parts.push(`< ${f.lt}`);
  if (f.le != null) parts.push(`≤ ${f.le}`);
  return parts.join(", ");
}

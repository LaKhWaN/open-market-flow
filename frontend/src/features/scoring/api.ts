import { ApiError, getJson, postJson } from "../../api/client";
import type { FieldErrorOut, ScoringEditorOut, ScoringUpdateOut, ScoringValidateOut } from "../../api/types";

export class ConflictError extends Error {}

export class InvalidConfigError extends Error {
  readonly errors: FieldErrorOut[];

  constructor(errors: FieldErrorOut[]) {
    super("Some values are invalid.");
    this.errors = errors;
  }
}

export const getScoring = () => getJson<ScoringEditorOut>("/api/config/scoring");

export const validateScoring = (config: Record<string, unknown>) =>
  postJson<ScoringValidateOut>("/api/config/scoring/validate", { config });

export async function updateScoring(config: Record<string, unknown>, baseHash: string): Promise<ScoringUpdateOut> {
  const res = await fetch("/api/config/scoring", {
    method: "PUT",
    headers: { Accept: "application/json", "Content-Type": "application/json", "X-OMF-Request": "1" },
    body: JSON.stringify({ config, base_hash: baseHash }),
  });
  if (res.ok) return (await res.json()) as ScoringUpdateOut;
  const body = (await res.json().catch(() => ({}))) as { detail?: unknown };
  if (res.status === 409) throw new ConflictError(typeof body.detail === "string" ? body.detail : "Conflict");
  if (res.status === 422 && body.detail && typeof body.detail === "object" && "errors" in body.detail) {
    throw new InvalidConfigError((body.detail as { errors: FieldErrorOut[] }).errors);
  }
  throw new ApiError(res.status, typeof body.detail === "string" ? body.detail : `HTTP ${res.status}`);
}

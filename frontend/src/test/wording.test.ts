import { describe, expect, it } from "vitest";
import indexHtml from "/index.html?raw";

const BANNED: RegExp[] = [
  /\bbuy(s|ing)?\b/i,
  /\bsell(s|ing)?\b/i,
  /\btargets?\b/i,
  /\bsure[-\s]?shot\b/i,
  /\brecommend\w*/i,
  /\binstitution\w*/i,
];

// Code files: scan only string literals and JSX text (so `event.target` in code is fine).
const codeFiles = import.meta.glob<string>(
  ["/src/**/*.{ts,tsx}", "!/src/**/*.test.{ts,tsx}", "!/src/api/schema.d.ts"],
  { query: "?raw", import: "default", eager: true },
);
// Data/markup files: scan everything.
const textFiles = import.meta.glob<string>(["/src/**/*.{json,md}"], {
  query: "?raw",
  import: "default",
  eager: true,
});

export function userFacingText(source: string): string[] {
  const out: string[] = [];
  for (const m of source.matchAll(/(["'`])((?:\\.|(?!\1)[^\\\n])*)\1/g)) out.push(m[2] ?? "");
  for (const m of source.matchAll(/>([^<>{}]+)</g)) out.push(m[1] ?? "");
  return out;
}

function violations(name: string, chunks: string[]): string[] {
  const found: string[] = [];
  for (const chunk of chunks) {
    for (const re of BANNED) {
      if (re.test(chunk)) found.push(`${name}: "${chunk.trim().slice(0, 80)}" matches ${re}`);
    }
  }
  return found;
}

describe("wording guard", () => {
  it("detects banned words in literals and JSX text (self-check)", () => {
    expect(violations("sample", userFacingText(`const a = "Sell now"; <p>A sure-shot pick</p>`))).toHaveLength(2);
    expect(violations("sample", userFacingText(`onChange={(e) => set(e.target.value)}`))).toHaveLength(0);
  });

  it("finds source files to scan", () => {
    expect(Object.keys(codeFiles).length).toBeGreaterThan(0);
  });

  it("has no banned words in user-facing strings", () => {
    const problems = [
      ...Object.entries(codeFiles).flatMap(([name, src]) => violations(name, userFacingText(src))),
      ...Object.entries(textFiles).flatMap(([name, src]) => violations(name, [src])),
      ...violations("index.html", [indexHtml]),
    ];
    expect(problems).toEqual([]);
  });
});

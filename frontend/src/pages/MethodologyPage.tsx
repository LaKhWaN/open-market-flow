import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { useMethodology } from "../hooks/useMethodology";

// Tailwind has no typography plugin here, so give each markdown element its styles directly.
const COMPONENTS: Components = {
  h1: ({ children }) => <h1 className="text-xl font-semibold">{children}</h1>,
  h2: ({ children }) => <h2 className="mt-8 text-lg font-semibold">{children}</h2>,
  h3: ({ children }) => <h3 className="mt-6 font-semibold">{children}</h3>,
  p: ({ children }) => <p className="mt-2 text-sm leading-6 text-slate-300">{children}</p>,
  ul: ({ children }) => <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-300">{children}</ul>,
  ol: ({ children }) => <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-slate-300">{children}</ol>,
  table: ({ children }) => (
    <div className="mt-3 overflow-x-auto">
      <table className="min-w-full text-left text-sm">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="border-b border-slate-700 px-2 py-1 font-medium">{children}</th>,
  td: ({ children }) => <td className="border-b border-slate-800 px-2 py-1 align-top">{children}</td>,
  code: ({ children }) => <code className="rounded bg-slate-800 px-1 py-0.5 text-[0.85em]">{children}</code>,
  pre: ({ children }) => <pre className="mt-3 overflow-x-auto rounded bg-slate-900 p-3 text-xs">{children}</pre>,
  a: ({ children, href }) => (
    <a href={href} className="underline hover:text-slate-100">
      {children}
    </a>
  ),
};

export function MethodologyPage() {
  const { data, error } = useMethodology();

  if (!data) {
    return (
      <div className="mx-auto max-w-3xl space-y-3">
        <h1 className="text-xl font-semibold">Methodology</h1>
        {error ? (
          <p role="alert" className="rounded border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-200">
            Could not load the methodology: {error}
          </p>
        ) : (
          <p className="text-sm text-slate-400">Loading…</p>
        )}
      </div>
    );
  }

  return (
    <article className="mx-auto max-w-3xl">
      <p className="mb-4 rounded border border-slate-800 bg-slate-900 p-3 text-xs text-slate-400">
        Generated from the same configuration the engine runs with, so it always matches the numbers on the board.
      </p>
      <Markdown remarkPlugins={[remarkGfm]} components={COMPONENTS}>
        {data.markdown}
      </Markdown>
    </article>
  );
}

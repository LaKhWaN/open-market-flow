import { Link } from "react-router";
import { DISCLAIMER_TEXT } from "../../lib/labels";

export function Disclaimer() {
  return (
    <footer className="border-t border-slate-800 px-4 py-3 text-xs text-slate-400">
      <div className="mx-auto max-w-screen-2xl">
        <p>{DISCLAIMER_TEXT}</p>
        <p className="mt-1">
          <Link to="/methodology" className="underline hover:text-slate-200">
            How every number is calculated
          </Link>
        </p>
      </div>
    </footer>
  );
}

import { Link } from "react-router";

export function NotFound() {
  return (
    <div className="py-12 text-center">
      <h1 className="text-xl font-semibold">Page not found</h1>
      <p className="mt-2 text-slate-400">
        <Link to="/" className="underline">
          Back to the board
        </Link>
      </p>
    </div>
  );
}

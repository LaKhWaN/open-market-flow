import { useId, useMemo, useState, type KeyboardEvent } from "react";
import { useUniverse } from "../../hooks/useUniverse";
import { cx } from "../../lib/cx";
import { searchUniverse } from "./detailModel";
import { unitWord } from "../../lib/format";

export function StockSearch({ onSelect }: { onSelect: (symbol: string) => void }) {
  const universe = useUniverse();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const results = useMemo(() => searchUniverse(universe, query), [universe, query]);
  const baseId = useId();
  const listId = `${baseId}-list`;
  const expanded = open && results.length > 0;

  const choose = (symbol: string) => {
    onSelect(symbol);
    setQuery("");
    setOpen(false);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      setActive((i) => Math.min(i + 1, Math.max(results.length - 1, 0)));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter") {
      const pick = results[active];
      if (expanded && pick) {
        e.preventDefault();
        choose(pick.symbol);
      }
    } else if (e.key === "Escape") {
      if (query !== "" || open) {
        e.stopPropagation(); // keep the drawer open; only clear the search
        setQuery("");
        setOpen(false);
      }
    }
  };

  return (
    <div className="relative">
      <label htmlFor={`${baseId}-input`} className="sr-only">
        {unitWord() === "stock" ? "Search F&O stocks" : "Search pairs"}
      </label>
      <input
        id={`${baseId}-input`}
        role="combobox"
        aria-expanded={expanded}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={expanded && results[active] ? `${baseId}-opt-${results[active].symbol}` : undefined}
        autoComplete="off"
        placeholder={unitWord() === "stock" ? "Search any F&O stock" : "Search any pair"}
        value={query}
        onChange={(e) => {
          setQuery(e.currentTarget.value);
          setOpen(true);
          setActive(0);
        }}
        onKeyDown={onKeyDown}
        onBlur={() => setOpen(false)}
        className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-sm placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
      />
      {expanded && (
        <ul
          id={listId}
          role="listbox"
          aria-label="Matching stocks"
          className="absolute z-50 mt-1 max-h-64 w-full overflow-y-auto rounded border border-slate-700 bg-slate-900 text-sm shadow-lg"
        >
          {results.map((u, i) => (
            <li
              key={u.symbol}
              id={`${baseId}-opt-${u.symbol}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => e.preventDefault()} // keep focus so the click lands before blur closes the list
              onClick={() => choose(u.symbol)}
              className={cx("cursor-pointer px-2 py-1", i === active && "bg-slate-800")}
            >
              <span className="font-semibold">{u.symbol}</span> <span className="text-slate-400">— {u.name}</span>
              {u.banned && <span className="ml-1 text-xs text-slate-500">(F&amp;O ban)</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

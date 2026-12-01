import { useSearchParams } from "react-router-dom";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { useEffect, useState } from "react";

/**
 * Search text, page and an optional filter for a list page, kept in the URL
 * (?q=&page=&type=) so going back from a detail page restores the list.
 */
export function useListSearch<F extends string>(defaultFilter?: F) {
  const [params, setParams] = useSearchParams();
  const [input, setInput] = useState(params.get("q") ?? "");
  const search = useDebouncedValue(input.trim(), 300);

  const page = Math.max(1, Number(params.get("page")) || 1);
  const filter = (params.get("type") as F | null) ?? defaultFilter;

  const update = (changes: Record<string, string | null>) => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        for (const [key, value] of Object.entries(changes)) {
          if (value === null || value === "") next.delete(key);
          else next.set(key, value);
        }
        return next;
      },
      { replace: true }
    );
  };

  // A new search starts from the first page
  useEffect(() => {
    if (search !== (params.get("q") ?? "")) {
      update({ q: search, page: null });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  return {
    input,
    setInput,
    search,
    page,
    setPage: (p: number) => update({ page: p > 1 ? String(p) : null }),
    filter,
    setFilter: (f: F) =>
      update({ type: f === defaultFilter ? null : f, page: null }),
  };
}

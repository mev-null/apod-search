import { useCallback, useEffect, useState } from "react";

function readQuery(): string {
  return new URLSearchParams(window.location.search).get("q")?.trim() ?? "";
}

/** The search text kept in the URL (``?q=``), so back, forward and shared links work. */
export function useSearchQuery(): [string, (query: string) => void] {
  const [query, setQuery] = useState(readQuery);

  useEffect(() => {
    const onPopState = () => setQuery(readQuery());
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const navigate = useCallback((next: string) => {
    const trimmed = next.trim();
    if (trimmed === readQuery()) return;
    const url = trimmed ? `?q=${encodeURIComponent(trimmed)}` : window.location.pathname;
    window.history.pushState(null, "", url);
    setQuery(trimmed);
    window.scrollTo({ top: 0 });
  }, []);

  return [query, navigate];
}

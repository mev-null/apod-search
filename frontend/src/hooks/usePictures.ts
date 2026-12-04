import { useCallback, useEffect, useRef, useState } from "react";

import { fetchPage, type Item } from "../api/pictures";

type State = {
  items: Item[];
  nextPageToken: string;
  loading: boolean;
  error: string;
};

const initial: State = { items: [], nextPageToken: "", loading: true, error: "" };

/**
 * Pages of the newest pictures, or of the results for ``query``; restarts when it changes.
 * The first page holds ``firstPageSize`` items, each later one ``pageSize``.
 */
export function usePictures(query: string, firstPageSize: number, pageSize: number) {
  const [state, setState] = useState<State>(initial);
  // Only the latest request may update the state.
  const requestId = useRef(0);

  const load = useCallback(
    async (pageToken: string) => {
      const id = ++requestId.current;
      setState((s) => ({ ...s, loading: true, error: "" }));
      try {
        const page = await fetchPage(query, pageToken ? pageSize : firstPageSize, pageToken);
        if (id !== requestId.current) return;
        setState((s) => ({
          items: pageToken ? [...s.items, ...page.items] : page.items,
          nextPageToken: page.nextPageToken,
          loading: false,
          error: "",
        }));
      } catch (e) {
        if (id !== requestId.current) return;
        setState((s) => ({ ...s, loading: false, error: e instanceof Error ? e.message : String(e) }));
      }
    },
    [query, firstPageSize, pageSize],
  );

  useEffect(() => {
    setState(initial);
    void load("");
  }, [load]);

  const loadMore = useCallback(() => {
    if (!state.loading && state.nextPageToken) void load(state.nextPageToken);
  }, [load, state.loading, state.nextPageToken]);

  return { ...state, loadMore, retry: () => void load(state.items.length ? state.nextPageToken : "") };
}

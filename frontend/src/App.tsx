import { useCallback, useMemo, useRef, useState } from "react";

import type { Item } from "./api/pictures";
import { DetailPanel } from "./components/DetailPanel";
import { Featured } from "./components/Featured";
import { PictureGrid } from "./components/PictureGrid";
import { SearchBox } from "./components/SearchBox";
import { usePictures } from "./hooks/usePictures";
import { useSearchQuery } from "./hooks/useSearchQuery";
import { pickSuggestions } from "./suggestions";
import { collapseInto, expandFrom } from "./viewTransition";

const PAGE_SIZE = 20;
// Home: the newest picture, then this many past ones until more are asked for.
const HOME_PAST_PICTURES = 5;
const SUGGESTION_COUNT = 4;

export function App() {
  const [query, search] = useSearchQuery();
  const home = query === "";
  const pictures = usePictures(query, home ? 1 + HOME_PAST_PICTURES : PAGE_SIZE, PAGE_SIZE);
  const [selected, setSelected] = useState<Item | null>(null);
  // Drawn again each time the home page is shown.
  const suggestions = useMemo(() => (home ? pickSuggestions(SUGGESTION_COUNT) : []), [home]);
  // The image the open picture was chosen from, which it grows from and shrinks back into.
  const origin = useRef<HTMLElement | null>(null);
  const open = useCallback((item: Item, from: HTMLElement | null) => {
    origin.current = from;
    expandFrom(from, () => setSelected(item));
  }, []);
  const close = useCallback(() => collapseInto(origin.current, () => setSelected(null)), []);
  const goTo = useCallback(
    (next: string) => {
      setSelected(null);
      search(next);
    },
    [search],
  );

  const { items, loading, error } = pictures;
  const [newest, ...rest] = items;

  return (
    <div className="page">
      {loading && <div className="progress" role="progressbar" aria-label="読み込み中" />}

      {home ? (
        <header className="home-header">
          <h1 className="wordmark">APOD Search</h1>
          <p className="tagline">NASA Astronomy Picture of the Day の写真検索</p>
          <SearchBox query={query} onSearch={goTo} large autoFocus />
          <div className="chips" aria-label="検索の例">
            {suggestions.map((example) => (
              <button key={example} type="button" className="chip" onClick={() => goTo(example)}>
                {example}
              </button>
            ))}
          </div>
        </header>
      ) : (
        <header className="top-bar">
          <div className="top-bar-inner">
          <a
            className="wordmark small"
            href="/"
            onClick={(e) => {
              e.preventDefault();
              goTo("");
            }}
          >
            APOD Search
          </a>
          <SearchBox query={query} onSearch={goTo} />
          </div>
        </header>
      )}

      <main className="content">
        {error && (
          <div className="notice" role="alert">
            <p>読み込みに失敗しました（{error}）</p>
            <button type="button" className="button-text" onClick={pictures.retry}>
              再試行
            </button>
          </div>
        )}

        {!loading && !error && items.length === 0 && (
          <div className="notice">
            {home ? (
              <p>写真が登録されていません。</p>
            ) : (
              <p>「{query}」に一致する写真はありません。</p>
            )}
          </div>
        )}

        {home && newest && <Featured item={newest} onSelect={open} />}
        {home && rest.length > 0 && (
          <h2 className="section-heading">過去の写真</h2>
        )}
        {!home && items.length > 0 && (
          <p className="result-summary">「{query}」の検索結果</p>
        )}
        <PictureGrid items={home ? rest : items} onSelect={open} />
        {pictures.nextPageToken && (
          <div className="more">
            <button type="button" className="button-outlined" disabled={loading} onClick={pictures.loadMore}>
              もっと見る
            </button>
          </div>
        )}
      </main>

      {selected && <DetailPanel item={selected} onClose={close} />}
    </div>
  );
}

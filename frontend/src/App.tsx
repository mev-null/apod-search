import { useCallback, useState } from "react";

import type { Item } from "./api/pictures";
import { DetailPanel } from "./components/DetailPanel";
import { Featured } from "./components/Featured";
import { PictureGrid } from "./components/PictureGrid";
import { SearchBox } from "./components/SearchBox";
import { usePictures } from "./hooks/usePictures";
import { useSearchQuery } from "./hooks/useSearchQuery";

const PAGE_SIZE = 24;
const EXAMPLES = ["spiral galaxy", "aurora over a frozen lake", "comet tail", "Saturn's rings"];

export function App() {
  const [query, search] = useSearchQuery();
  const pictures = usePictures(query, PAGE_SIZE);
  const [selected, setSelected] = useState<Item | null>(null);
  const close = useCallback(() => setSelected(null), []);
  const goTo = useCallback(
    (next: string) => {
      setSelected(null);
      search(next);
    },
    [search],
  );

  const { items, loading, error } = pictures;
  const [newest, ...rest] = items;
  const home = query === "";

  return (
    <div className={selected ? "page with-detail" : "page"}>
      {loading && <div className="progress" role="progressbar" aria-label="読み込み中" />}

      {home ? (
        <header className="home-header">
          <h1 className="wordmark">APOD Search</h1>
          <p className="tagline">NASA の天体写真を、説明文の意味で探す</p>
          <SearchBox query={query} onSearch={goTo} large autoFocus />
          <div className="chips" aria-label="検索の例">
            {EXAMPLES.map((example) => (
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
            <p>写真を読み込めませんでした（{error}）。</p>
            <button type="button" className="button-text" onClick={pictures.retry}>
              再読み込み
            </button>
          </div>
        )}

        {!loading && !error && items.length === 0 && (
          <div className="notice">
            {home ? (
              <p>写真がまだありません。取り込みを実行すると、ここに表示されます。</p>
            ) : (
              <p>「{query}」に近い写真は見つかりませんでした。別の言葉で検索してください。</p>
            )}
          </div>
        )}

        {home && newest && <Featured item={newest} onSelect={setSelected} />}
        {home && rest.length > 0 && (
          <h2 className="section-heading">最近の写真</h2>
        )}
        {!home && items.length > 0 && (
          <p className="result-summary">「{query}」に意味の近い順</p>
        )}
        <PictureGrid
          items={home ? rest : items}
          onSelect={setSelected}
          onEndReached={pictures.loadMore}
        />
      </main>

      {selected && <DetailPanel item={selected} onClose={close} />}
    </div>
  );
}

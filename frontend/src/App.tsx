import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { api, type Picture } from "./api/client";
import { LatestPicture } from "./components/LatestPicture";
import { PictureCard } from "./components/PictureCard";

const PAGE_SIZE = 12;

type Item = { picture: Picture; score?: number };
type Page = { items: Item[]; nextPageToken: string };

/** One page of the newest pictures, or of the search results for ``query``. */
async function fetchPage(query: string, pageToken: string): Promise<Page> {
  const paging = { pageSize: PAGE_SIZE, pageToken: pageToken || undefined };
  if (query) {
    const { data, error } = await api.GET("/v1/pictures:search", {
      params: { query: { query, ...paging } },
    });
    if (error) throw new Error(error.title);
    return {
      items: data.results.map((r) => ({ picture: r.picture, score: r.score })),
      nextPageToken: data.nextPageToken,
    };
  }
  const { data, error } = await api.GET("/v1/pictures", { params: { query: paging } });
  if (error) throw new Error(error.title);
  return { items: data.pictures.map((picture) => ({ picture })), nextPageToken: data.nextPageToken };
}

export function App() {
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<Item[]>([]);
  const [nextPageToken, setNextPageToken] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  // Only the latest request may update the page.
  const requestId = useRef(0);

  const load = useCallback(async (q: string, pageToken: string) => {
    const id = ++requestId.current;
    setLoading(true);
    setError("");
    try {
      const page = await fetchPage(q, pageToken);
      if (id !== requestId.current) return;
      setItems((prev) => (pageToken ? [...prev, ...page.items] : page.items));
      setNextPageToken(page.nextPageToken);
    } catch (e) {
      if (id === requestId.current) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (id === requestId.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(query, "");
  }, [load, query]);

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    setQuery(input.trim());
  };

  let status = "";
  if (loading) status = "読み込み中…";
  else if (error) status = `読み込みに失敗しました: ${error}`;
  else if (items.length === 0) status = "該当する写真がありません。";
  else status = query ? `「${query}」の検索結果 ${items.length} 件` : `新しい順に ${items.length} 件`;

  return (
    <main>
      <h1>APOD Search</h1>
      <LatestPicture />
      <form onSubmit={onSubmit}>
        <input
          type="search"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="例: a spiral galaxy seen face-on"
          aria-label="検索する文章"
        />
        <button type="submit">検索</button>
      </form>
      <div className="status" role="status">
        {status}
      </div>
      <div className="grid">
        {items.map(({ picture, score }) => (
          <PictureCard key={picture.id} picture={picture} score={score} />
        ))}
      </div>
      {nextPageToken && (
        <button className="more" disabled={loading} onClick={() => void load(query, nextPageToken)}>
          もっと見る
        </button>
      )}
      <footer>
        NASA の Astronomy Picture of the Day を、説明文の意味で検索します。英語での検索を推奨します。
      </footer>
    </main>
  );
}

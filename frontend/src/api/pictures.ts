import { api, type Picture } from "./client";

export type Item = { picture: Picture; score?: number };
export type Page = { items: Item[]; nextPageToken: string };

/** One page of the newest pictures, or of the search results for ``query`` when it is set. */
export async function fetchPage(query: string, pageSize: number, pageToken: string): Promise<Page> {
  const paging = { pageSize, pageToken: pageToken || undefined };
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

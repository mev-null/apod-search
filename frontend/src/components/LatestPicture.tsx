import { useEffect, useState } from "react";

import { api, type Picture } from "../api/client";
import { PictureCard } from "./PictureCard";

/** Today in US Eastern time, the time zone APOD publishes in, as YYYY-MM-DD. */
function apodToday(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date());
}

/** The newest picture, labelled as today's when it was published today. */
export function LatestPicture() {
  const [latest, setLatest] = useState<Picture | null>(null);

  useEffect(() => {
    let active = true;
    api
      .GET("/v1/pictures", { params: { query: { pageSize: 1 } } })
      .then(({ data }) => {
        if (active) setLatest(data?.pictures[0] ?? null);
      })
      .catch(() => {
        // The page works without the featured picture.
      });
    return () => {
      active = false;
    };
  }, []);

  if (latest === null) return null;
  const label = latest.publishedOn === apodToday() ? "今日の一枚" : "最新の一枚";
  return (
    <section className="latest">
      <PictureCard picture={latest} label={label} featured />
    </section>
  );
}

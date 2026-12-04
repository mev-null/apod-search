import { useEffect, useRef } from "react";

import type { Item } from "../api/pictures";
import { formatDate } from "../format";

type Props = {
  items: Item[];
  onSelect: (item: Item) => void;
  onEndReached: () => void;
};

/** Image tiles; reaching the end of the grid asks for the next page. */
export function PictureGrid({ items, onSelect, onEndReached }: Props) {
  const sentinel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = sentinel.current;
    if (element === null) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) onEndReached();
      },
      { rootMargin: "600px" },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [onEndReached]);

  return (
    <>
      <ul className="grid">
        {items.map((item) => (
          <li key={item.picture.id}>
            <button type="button" className="tile" onClick={() => onSelect(item)}>
              <img src={item.picture.imageUrl} alt="" loading="lazy" decoding="async" />
              <span className="tile-title">{item.picture.title}</span>
              <span className="tile-date">{formatDate(item.picture.publishedOn)}</span>
            </button>
          </li>
        ))}
      </ul>
      <div ref={sentinel} />
    </>
  );
}

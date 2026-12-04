import type { Item } from "../api/pictures";
import { formatDate } from "../format";

type Props = {
  items: Item[];
  onSelect: (item: Item, from: HTMLElement | null) => void;
};

/** Image tiles. */
export function PictureGrid({ items, onSelect }: Props) {
  return (
    <ul className="grid">
      {items.map((item) => (
        <li key={item.picture.id}>
          <button
            type="button"
            className="tile"
            onClick={(e) => onSelect(item, e.currentTarget.querySelector("img"))}
          >
            <img src={item.picture.imageUrl} alt="" loading="lazy" decoding="async" />
            <span className="tile-title">{item.picture.title}</span>
            <span className="tile-date">{formatDate(item.picture.publishedOn)}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

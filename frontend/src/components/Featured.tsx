import type { Item } from "../api/pictures";
import { apodToday, formatDate } from "../format";

type Props = {
  item: Item;
  onSelect: (item: Item, from: HTMLElement | null) => void;
};

/** The newest picture, called today's when it was published today. */
export function Featured({ item, onSelect }: Props) {
  const { picture } = item;
  const isToday = picture.publishedOn === apodToday();
  return (
    <section className="featured" aria-labelledby="featured-heading">
      <h2 id="featured-heading" className="section-heading">
        {isToday ? "今日の写真" : "最新の写真"}
      </h2>
      <button type="button" className="featured-card" onClick={(e) => onSelect(item, e.currentTarget.querySelector("img"))}>
        <img src={picture.imageUrl} alt="" decoding="async" />
        <span className="featured-text">
          <span className="featured-title">{picture.title}</span>
          <span className="featured-date">{formatDate(picture.publishedOn)}</span>
          <span className="featured-explanation" lang="en">
            {picture.explanation}
          </span>
        </span>
      </button>
    </section>
  );
}

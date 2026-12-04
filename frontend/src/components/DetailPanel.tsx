import { useEffect, useRef } from "react";

import type { Item } from "../api/pictures";
import { formatDate } from "../format";
import { CloseIcon, OpenInNewIcon } from "./icons";

type Props = {
  item: Item;
  onClose: () => void;
};

/** One picture in full, over the whole page. */
export function DetailPanel({ item, onClose }: Props) {
  const { picture, score } = item;
  const closeButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = overflow;
    };
  }, []);

  useEffect(() => {
    closeButton.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose, picture.id]);

  return (
    <div className="detail" role="dialog" aria-modal="true" aria-labelledby="detail-title">
      <div className="detail-bar">
        <button ref={closeButton} type="button" className="icon-button" aria-label="閉じる" onClick={onClose}>
          <CloseIcon />
        </button>
      </div>
      <a className="detail-image" href={picture.imageUrl} target="_blank" rel="noopener noreferrer">
        <img src={picture.imageUrl} alt={picture.title} style={{ viewTransitionName: "picture" }} />
      </a>
      <div className="detail-body">
        <h2 id="detail-title">{picture.title}</h2>
        <p className="detail-meta">
          {formatDate(picture.publishedOn)}
          {score !== undefined && <span className="score">類似度 {score.toFixed(2)}</span>}
        </p>
        <a className="button-tonal" href={picture.imageUrl} target="_blank" rel="noopener noreferrer">
          <OpenInNewIcon />
          元画像を開く
        </a>
        <p className="detail-explanation" lang="en">
          {picture.explanation}
        </p>
      </div>
    </div>
  );
}

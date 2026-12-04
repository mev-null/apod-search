import type { Picture } from "../api/client";

type Props = {
  picture: Picture;
  score?: number;
  label?: string;
  featured?: boolean;
};

/** One picture: the image links to the full-size file. */
export function PictureCard({ picture, score, label, featured = false }: Props) {
  const meta =
    score === undefined ? picture.publishedOn : `${picture.publishedOn} · 類似度 ${score.toFixed(3)}`;
  return (
    <a
      className={featured ? "card featured" : "card"}
      href={picture.imageUrl}
      target="_blank"
      rel="noopener noreferrer"
    >
      <img src={picture.imageUrl} alt={picture.title} loading="lazy" />
      <div className="body">
        {label && <div className="label">{label}</div>}
        <h2>{picture.title}</h2>
        <div className="meta">{meta}</div>
        <p className="explanation">{picture.explanation}</p>
      </div>
    </a>
  );
}

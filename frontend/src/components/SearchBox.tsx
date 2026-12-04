import { useEffect, useRef, useState, type FormEvent } from "react";

import { CloseIcon, SearchIcon } from "./icons";

type Props = {
  query: string;
  onSearch: (query: string) => void;
  large?: boolean;
  autoFocus?: boolean;
};

/** The search field; "/" anywhere on the page focuses it, as on Google. */
export function SearchBox({ query, onSearch, large = false, autoFocus = false }: Props) {
  const [text, setText] = useState(query);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => setText(query), [query]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      const typing = target.isContentEditable || ["INPUT", "TEXTAREA"].includes(target.tagName);
      if (event.key === "/" && !typing) {
        event.preventDefault();
        input.current?.focus();
        input.current?.select();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    input.current?.blur();
    onSearch(text);
  };

  return (
    <form className={large ? "search-box large" : "search-box"} role="search" onSubmit={submit}>
      <SearchIcon className="search-icon" />
      <input
        ref={input}
        type="search"
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="英語で検索（例: spiral galaxy）"
        aria-label="写真を検索"
        autoFocus={autoFocus}
        enterKeyHint="search"
      />
      {text && (
        <button
          type="button"
          className="icon-button"
          aria-label="入力を消去"
          onClick={() => {
            setText("");
            input.current?.focus();
          }}
        >
          <CloseIcon />
        </button>
      )}
    </form>
  );
}

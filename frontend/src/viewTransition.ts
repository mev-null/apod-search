import { flushSync } from "react-dom";

const NAME = "picture";

function animated(element: HTMLElement | null): element is HTMLElement {
  return (
    element !== null &&
    element.isConnected &&
    typeof document.startViewTransition === "function" &&
    !window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

/** Runs ``open`` so that ``from`` appears to grow into the element named "picture" it renders. */
export function expandFrom(from: HTMLElement | null, open: () => void): void {
  if (!animated(from)) return open();
  from.style.viewTransitionName = NAME;
  document.startViewTransition(() => {
    from.style.viewTransitionName = "";
    flushSync(open);
  });
}

/** Runs ``close`` so that the element named "picture" appears to shrink back into ``to``. */
export function collapseInto(to: HTMLElement | null, close: () => void): void {
  if (!animated(to)) return close();
  const transition = document.startViewTransition(() => {
    flushSync(close);
    to.style.viewTransitionName = NAME;
  });
  void transition.finished.finally(() => {
    to.style.viewTransitionName = "";
  });
}

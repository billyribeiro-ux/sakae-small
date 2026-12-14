import type { Attachment } from "svelte/attachments";
import { createAttachmentKey } from "svelte/attachments";
import gsap from "gsap";

/** Svelte 5.60 `{@attach ...}` attachment with deterministic GSAP cleanup. */
export function fadeReveal(duration = 0.35): Attachment<HTMLElement> {
  return (element) => {
    const tween = gsap.fromTo(
      element,
      { opacity: 0, y: 8 },
      { opacity: 1, y: 0, duration, ease: "power2.out" },
    );
    return () => {
      tween.kill();
    };
  };
}

/** Programmatic attachment spread via `createAttachmentKey()`. */
export function focusRingProps(): Record<symbol, Attachment<HTMLElement>> {
  const key = createAttachmentKey();
  return {
    [key]: (node) => {
      node.dataset.focusReady = "true";
      return () => {
        delete node.dataset.focusReady;
      };
    },
  };
}

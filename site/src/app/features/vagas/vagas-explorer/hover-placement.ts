export interface RectLike {
  top: number;
  bottom: number;
  left: number;
  right: number;
  width: number;
  height: number;
}

export interface HoverPlacement {
  left: number;
  top: number;
  maxHeight: number | null;
}

export function calculateHoverPlacement(
  anchor: RectLike,
  panel: Pick<RectLike, 'width' | 'height'>,
  viewport: { width: number; height: number },
): HoverPlacement {
  const roomRight = anchor.right + 8 + panel.width <= viewport.width - 12;
  const roomLeft = anchor.left - panel.width - 8 >= 12;
  let left: number;
  let top: number;
  let maxHeight: number | null = null;
  if (roomRight || roomLeft) {
    left = roomRight ? anchor.right + 8 : anchor.left - panel.width - 8;
    top = Math.max(12, Math.min(anchor.top, viewport.height - panel.height - 12));
  } else {
    const below = viewport.height - anchor.bottom - 20;
    const above = anchor.top - 20;
    const height = Math.min(panel.height, Math.max(below, above));
    maxHeight = height;
    left = Math.max(12, Math.min(anchor.left, viewport.width - panel.width - 12));
    top = below >= above ? anchor.bottom + 8 : anchor.top - height - 8;
  }
  return { left, top, maxHeight };
}

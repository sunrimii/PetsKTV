import { z } from 'zod';

const rectSchema = z.object({
  x: z.number().min(0), y: z.number().min(0),
  w: z.number().min(.26), h: z.number().min(.10),
});
type Rect = z.infer<typeof rectSchema>;
type ViewportRect = Rect & { area: DOMRect };
const directions: Readonly<Record<string, readonly [number, number]>> = {
  ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1],
};

export function attachSubtitleWindow(panel: HTMLElement, stage: HTMLElement) {
  const key = 'ktv-lyrics-window-v1';
  let drag: { rect: ViewportRect; id: number; x: number; y: number; next?: Rect } | undefined;
  const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));

  function apply({ x, y, w, h }: Rect) {
    panel.style.inset = `${y * 100}% auto auto ${x * 100}%`;
    panel.style.width = `${w * 100}%`;
    panel.style.height = `${h * 100}%`;
  }

  function save(rect: Rect) {
    try {
      localStorage.setItem(key, JSON.stringify(rect));
    } catch { /* Layout still works without storage. */ }
  }

  function current(): ViewportRect {
    const area = (panel.offsetParent || stage).getBoundingClientRect();
    const rect = panel.getBoundingClientRect();
    return {
      area,
      x: (rect.left - area.left) / area.width,
      y: (rect.top - area.top) / area.height,
      w: rect.width / area.width,
      h: rect.height / area.height,
    };
  }

  function move(rect: Rect, edge: string, dx: number, dy: number): Rect {
    let { x, y, w, h } = rect;
    if (edge === 'move') {
      x = clamp(x + dx, 0, 1 - w);
      y = clamp(y + dy, 0, 1 - h);
    } else {
      if (edge.includes('e')) w = clamp(w + dx, .26, 1 - x);
      if (edge.includes('s')) h = clamp(h + dy, .10, 1 - y);
      if (edge.includes('w')) {
        const right = x + w;
        x = clamp(x + dx, 0, right - .26);
        w = right - x;
      }
      if (edge.includes('n')) {
        const bottom = y + h;
        y = clamp(y + dy, 0, bottom - .10);
        h = bottom - y;
      }
    }
    const next = { x, y, w, h };
    apply(next);
    return next;
  }

  for (const handle of panel.querySelectorAll<HTMLElement>('[data-edge]')) {
    const { edge } = handle.dataset;
    if (!edge) continue;
    handle.addEventListener('pointerdown', event => {
      if (!event.isPrimary || event.button !== 0) return;
      event.preventDefault();
      handle.setPointerCapture(event.pointerId);
      drag = { rect: current(), id: event.pointerId, x: event.clientX, y: event.clientY };
      panel.classList.add('adjusting');
    });
    handle.addEventListener('pointermove', event => {
      if (drag?.id !== event.pointerId) return;
      drag.next = move(drag.rect, edge, (event.clientX - drag.x) / drag.rect.area.width,
                       (event.clientY - drag.y) / drag.rect.area.height);
    });
    handle.addEventListener('lostpointercapture', event => {
      if (drag?.id !== event.pointerId) return;
      if (drag.next) save(drag.next);
      drag = undefined;
      panel.classList.remove('adjusting');
    });
    handle.addEventListener('click', event => event.stopPropagation());
    handle.addEventListener('keydown', event => {
      const delta = directions[event.key];
      if (!delta) return;
      event.preventDefault();
      event.stopPropagation();
      const amount = event.shiftKey ? .05 : .015;
      save(move(current(), edge, delta[0] * amount, delta[1] * amount));
    });
  }

  try {
    const raw = localStorage.getItem(key);
    const saved = rectSchema.safeParse(raw ? JSON.parse(raw) : null);
    if (saved.success && saved.data.x + saved.data.w <= 1.001 && saved.data.y + saved.data.h <= 1.001) {
      apply(saved.data);
    }
  } catch { /* Ignore stale layout preferences. */ }

}


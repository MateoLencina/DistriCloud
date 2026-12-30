/**
 * Utilidades compartidas de UX para listados y modales de Pedidos (#54):
 * 1. Posicionamiento fijo respecto al viewport para el menú contextual (⋮) sin recortes.
 * 2. Área desplazable progresiva estilo Odoo al cargar múltiples renglones de factura.
 */

export const INITIAL_ORDER_LINES_RUNWAY_PX = 240;

export function computeFloatingMenuStyle(
  trigger: EventTarget | null,
  estimatedMenuHeight = 275,
): Record<string, string> {
  if (!(trigger instanceof HTMLElement) || typeof window === 'undefined') {
    return { top: '80px', right: '24px' };
  }
  const btn = trigger.closest('button') ?? trigger;
  const rect = btn.getBoundingClientRect();
  const vw = window.innerWidth || 1024;
  const vh = window.innerHeight || 768;
  const rightPx = Math.max(8, Math.round(vw - rect.right));
  const spaceBelow = vh - rect.bottom;

  if (spaceBelow < estimatedMenuHeight && rect.top > spaceBelow) {
    return {
      bottom: `${Math.max(8, Math.round(vh - rect.top + 4))}px`,
      right: `${rightPx}px`,
    };
  }

  return {
    top: `${Math.max(8, Math.round(rect.bottom + 4))}px`,
    right: `${rightPx}px`,
  };
}

export function computeExpandedRunwayPx(
  container: HTMLElement,
  currentRunway: number,
  lineCount: number,
  prevScrollTop: number,
): { nextRunway: number; nextScrollTop: number } {
  const { scrollTop, clientHeight, scrollHeight } = container;
  const isScrollingDown = scrollTop > prevScrollTop;
  const distanceToBottom = scrollHeight - (scrollTop + clientHeight);
  const maxRunway = Math.max(480, Math.round(clientHeight * 0.85) + lineCount * 24);

  if (isScrollingDown && distanceToBottom <= 72 && currentRunway < maxRunway) {
    return {
      nextRunway: Math.min(maxRunway, currentRunway + 140),
      nextScrollTop: scrollTop,
    };
  }

  return {
    nextRunway: currentRunway,
    nextScrollTop: scrollTop,
  };
}

export function scrollOrderLineIntoComfortView(
  container: HTMLElement | undefined,
  inputEl: HTMLElement | undefined,
): void {
  if (!container || !inputEl) {
    return;
  }
  const containerRect = container.getBoundingClientRect();
  const inputRect = inputEl.getBoundingClientRect();
  const comfortBottomLimit = containerRect.top + containerRect.height * 0.62;

  if (inputRect.bottom > comfortBottomLimit) {
    const delta = inputRect.bottom - comfortBottomLimit;
    container.scrollTo({
      top: container.scrollTop + delta,
      behavior: 'smooth',
    });
  } else if (inputRect.top < containerRect.top + 44) {
    const delta = containerRect.top + 44 - inputRect.top;
    container.scrollTo({
      top: Math.max(0, container.scrollTop - delta),
      behavior: 'smooth',
    });
  }
}

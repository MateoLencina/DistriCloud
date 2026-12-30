import {
  INITIAL_ORDER_LINES_RUNWAY_PX,
  computeExpandedRunwayPx,
  computeFloatingMenuStyle,
} from './order-ui-helpers';

describe('order-ui-helpers (#54)', () => {
  it('positions floating kebab menu downward or flips upward near viewport bottom', () => {
    const btn = document.createElement('button');
    btn.getBoundingClientRect = () =>
      ({
        top: 120,
        bottom: 150,
        left: 700,
        right: 730,
        width: 30,
        height: 30,
        x: 700,
        y: 120,
        toJSON: () => ({}),
      }) as DOMRect;

    const downStyle = computeFloatingMenuStyle(btn, 250);
    expect(downStyle['top']).toBe('154px');
    expect(downStyle['right']).toBeDefined();

    // Cuando el botón está pegado al borde inferior de una ventana achicada, abre hacia arriba
    const nearBottomTop = Math.max(400, (window.innerHeight || 768) - 50);
    btn.getBoundingClientRect = () =>
      ({
        top: nearBottomTop,
        bottom: nearBottomTop + 30,
        left: 500,
        right: 530,
        width: 30,
        height: 30,
        x: 500,
        y: nearBottomTop,
        toJSON: () => ({}),
      }) as DOMRect;

    const upStyle = computeFloatingMenuStyle(btn, 250);
    expect(upStyle['bottom']).toBeDefined();
    expect(upStyle['top']).toBeUndefined();
  });

  it('expands order-lines scroll runway progressively when scrolling down near bottom', () => {
    const fakeContainer = {
      scrollTop: 320,
      clientHeight: 400,
      scrollHeight: 750,
    } as HTMLElement;

    const step1 = computeExpandedRunwayPx(
      fakeContainer,
      INITIAL_ORDER_LINES_RUNWAY_PX,
      12,
      200,
    );
    expect(step1.nextRunway).toBe(INITIAL_ORDER_LINES_RUNWAY_PX + 140);

    // Al subir el scroll no aumenta innecesariamente el espacio inferior
    const scrollingUp = computeExpandedRunwayPx(
      { scrollTop: 180, clientHeight: 400, scrollHeight: 890 } as HTMLElement,
      step1.nextRunway,
      12,
      320,
    );
    expect(scrollingUp.nextRunway).toBe(step1.nextRunway);
  });
});

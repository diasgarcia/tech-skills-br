import { calculateHoverPlacement } from './hover-placement';

describe('calculateHoverPlacement', () => {
  it('posiciona à direita quando há espaço', () => {
    const placement = calculateHoverPlacement(
      { top: 100, bottom: 130, left: 100, right: 200, width: 100, height: 30 },
      { width: 400, height: 300 },
      { width: 1200, height: 900 },
    );

    expect(placement).toEqual({ left: 208, top: 100, maxHeight: null });
  });

  it('posiciona à esquerda quando só há espaço desse lado', () => {
    const placement = calculateHoverPlacement(
      { top: 100, bottom: 130, left: 500, right: 600, width: 100, height: 30 },
      { width: 400, height: 300 },
      { width: 1000, height: 1000 },
    );

    expect(placement).toEqual({ left: 92, top: 100, maxHeight: null });
  });

  it('sem espaço nas laterais posiciona abaixo e limita a altura', () => {
    const placement = calculateHoverPlacement(
      { top: 100, bottom: 130, left: 10, right: 440, width: 430, height: 30 },
      { width: 430, height: 430 },
      { width: 500, height: 500 },
    );

    expect(placement.top).toBeGreaterThan(130);
    expect(placement.maxHeight).toBeLessThanOrEqual(350);
    expect(placement.left).toBe(12);
  });

  it('escolhe o lado com mais espaço vertical', () => {
    const placement = calculateHoverPlacement(
      { top: 400, bottom: 430, left: 10, right: 440, width: 430, height: 30 },
      { width: 430, height: 430 },
      { width: 500, height: 500 },
    );

    expect(placement).toEqual({ left: 12, top: 12, maxHeight: 380 });
  });
});

import { drawEffort, stopAt } from './draw-effort';

/** A canvas that only counts what is drawn on it. */
function paper() {
  const drawn = { dots: 0, bars: 0, stops: 0 };
  const canvas = {
    fillStyle: '',
    clearRect: () => undefined,
    fillRect: (_x: number, _y: number, width: number, height: number) => (height > width ? drawn.bars++ : drawn.dots++),
    beginPath: () => undefined,
    arc: () => drawn.stops++,
    fill: () => undefined,
  };
  return { drawn, canvas: canvas as unknown as CanvasRenderingContext2D };
}

function drawnAt(level: number, usual = 2) {
  const { drawn, canvas } = paper();
  drawEffort(canvas, { width: 300, height: 40, thumb: stopAt(level, 5, 300), levels: 5, usual, colour: '0, 0, 0', time: 0 });
  return drawn;
}

describe('drawEffort', () => {
  it('fills the track more the higher the level is', () => {
    expect(drawnAt(4).dots).toBeGreaterThan(drawnAt(2).dots);
    expect(drawnAt(2).dots).toBeGreaterThan(drawnAt(1).dots);
  });

  it('marks the stops still ahead, the usual level with a bar', () => {
    expect(drawnAt(1)).toMatchObject({ bars: 1, stops: 2 });
    expect(drawnAt(2)).toMatchObject({ bars: 0, stops: 2 }); // the thumb is on the usual level
    expect(drawnAt(4)).toMatchObject({ bars: 0, stops: 0 });
  });

  it('puts the stops from one end of the track to the other', () => {
    expect([stopAt(0, 5, 300), stopAt(4, 5, 300)]).toEqual([17, 283]);
    expect(stopAt(0, 1, 300)).toBe(17);
  });
});

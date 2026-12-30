import { EffortDrawing } from './interfaces/effort-drawing';

const CELL = 4; // px: a dot and the gap after it
const DOT = 2;
const EDGE = 9; // px kept free at the track's ends, above and below

/** The same "random" number for the same cell every time: the pattern stays, only its light changes. */
function noise(x: number, y: number): number {
  const n = Math.sin(x * 127.1 + y * 311.7) * 43758.5453;
  return n - Math.floor(n);
}

/** Where a level's stop is on a track this wide. */
export function stopAt(level: number, levels: number, width: number): number {
  const pad = 17;
  return levels < 2 ? pad : pad + ((width - pad * 2) * level) / (levels - 1);
}

/**
 * Draws the effort track: dots up to the thumb, more of them and brighter the higher the level, twinkling with
 * `time`; the stops after it, the usual level's as a small bar.
 */
export function drawEffort(canvas: CanvasRenderingContext2D, now: EffortDrawing): void {
  const { width, height, thumb, levels, usual, colour, time } = now;
  canvas.clearRect(0, 0, width, height);
  const part = levels < 2 ? 1 : Math.max(0, Math.min(1, (thumb - 17) / (width - 34)));
  const share = 0.2 + 0.42 * part;
  for (let y = 0; y * CELL + EDGE < height - EDGE + 1; y++) {
    for (let x = 0; x * CELL + EDGE < thumb - 12; x++) {
      const own = noise(x, y);
      const group = noise(Math.floor(x / 3) + 90, Math.floor(y / 3) + 7);
      if (own * 0.6 + group * 0.4 > share + 0.08) continue;
      const beat = 0.5 + 0.5 * Math.sin(time / 420 + own * 40);
      canvas.fillStyle = `rgba(${colour}, ${(0.22 + 0.6 * beat * (0.5 + 0.5 * part)).toFixed(2)})`;
      canvas.fillRect(x * CELL + EDGE, y * CELL + EDGE, DOT, DOT);
    }
  }
  canvas.fillStyle = `rgba(${colour}, 0.5)`;
  for (let level = 0; level < levels; level++) {
    const x = stopAt(level, levels, width);
    if (x < thumb + 14) continue;
    if (level === usual) canvas.fillRect(x - 1, height / 2 - 7, 2, 14);
    else {
      canvas.beginPath();
      canvas.arc(x, height / 2, 2, 0, 7);
      canvas.fill();
    }
  }
}

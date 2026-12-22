import { describe, expect, it } from 'vitest';
import { LIGHT, SPEEDS, TILE, scatter } from './backdrop.js';

describe('backdrop', () => {
	it('places the same fruits on every run', () => {
		expect(scatter(LIGHT, 7)).toEqual(scatter(LIGHT, 7));
	});

	it('keeps every fruit apart from the others, across the repeat of the tile too', () => {
		const spots = scatter(LIGHT, 7);
		expect(spots.length).toBeGreaterThanOrEqual(15);
		const centre = (s: (typeof spots)[number]) => [(s.x / 100) * 1280 + s.size / 2, s.y + s.size / 2];
		for (const [i, a] of spots.entries()) {
			for (const b of spots.slice(i + 1)) {
				const [ax, ay] = centre(a);
				const [bx, by] = centre(b);
				const dy = Math.min(Math.abs(ay - by), TILE - Math.abs(ay - by));
				expect(Math.hypot(ax - bx, dy)).toBeGreaterThan((a.size + b.size) / 2);
			}
		}
	});

	it('keeps fruits inside the tile and the page width', () => {
		for (const spot of scatter(LIGHT, 7)) {
			expect(spot.y + spot.size).toBeLessThanOrEqual(TILE);
			expect(spot.x).toBeGreaterThanOrEqual(0);
			expect(spot.x).toBeLessThan(100);
		}
	});

	it('moves far layers slower', () => {
		expect(SPEEDS[0]).toBeLessThan(SPEEDS[1]);
		expect(SPEEDS[1]).toBeLessThan(SPEEDS[2]);
	});
});

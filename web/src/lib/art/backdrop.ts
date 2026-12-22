/** Where the fruits of the page background stand. The same for every visit, so the server
 * and the browser draw the same picture. */
import type { Kind } from './Fruit.svelte';

export type Spot = {
	kind: Kind;
	/** Left edge, percent of the page width. */
	x: number;
	/** Top edge inside the repeated tile, px. */
	y: number;
	size: number;
	rotate: number;
	/** 0 far and slow ... 2 near and quicker. */
	layer: number;
	/** Shown on wide screens only, so that a phone is not crowded. */
	wide: boolean;
};

export const LIGHT: Kind[] = ['pear', 'apple', 'peach', 'banana', 'lemon', 'carrot', 'corn', 'pod', 'cauliflower'];
export const DARK: Kind[] = ['blueberries', 'eggplant', 'pomegranate', 'plum', 'grapes', 'beet', 'cherries'];
/** How fast each layer follows the scroll: a share of the scrolled distance. */
export const SPEEDS = [0.18, 0.32, 0.5];
/** The pattern repeats every TILE px down the page. */
export const TILE = 1500;
/** The width the gaps are counted for; on a narrower screen only the "wide" fruits drop out. */
const WIDTH = 1280;
const SIZES = [
	[46, 62],
	[60, 80],
	[76, 98]
];
const OPACITY = [0.38, 0.48, 0.58];

export function opacity(layer: number): number {
	return OPACITY[layer];
}

/** A small seeded random generator (mulberry32): the same numbers on every run. */
function random(seed: number): () => number {
	let state = seed >>> 0;
	return () => {
		state = (state + 0x6d2b79f5) >>> 0;
		let t = state;
		t = Math.imul(t ^ (t >>> 15), t | 1);
		t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
		return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
	};
}

/** Fruits scattered over one tile, each apart from the others by at least `gap` px. */
export function scatter(kinds: Kind[], seed: number, count = 30, gap = 120): Spot[] {
	const next = random(seed);
	const spots: Spot[] = [];
	for (let attempt = 0; spots.length < count && attempt < count * 60; attempt++) {
		const layer = Math.floor(next() * 3);
		const [low, high] = SIZES[layer];
		const size = Math.round(low + next() * (high - low));
		const px = next() * (WIDTH - size);
		const y = Math.round(next() * (TILE - size));
		const cx = px + size / 2;
		const cy = y + size / 2;
		// The tile repeats, so a fruit near its bottom must keep away from those near its top.
		const crowded = spots.some((spot) => {
			const sx = (spot.x / 100) * WIDTH + spot.size / 2;
			const sy = spot.y + spot.size / 2;
			const dy = Math.min(Math.abs(cy - sy), TILE - Math.abs(cy - sy));
			return Math.hypot(cx - sx, dy) < gap + (size + spot.size) / 4;
		});
		if (crowded) continue;
		spots.push({
			kind: kinds[spots.length % kinds.length],
			x: Math.round((px / WIDTH) * 1000) / 10,
			y,
			size,
			rotate: Math.round(next() * 70 - 35),
			layer,
			wide: spots.length % 3 === 2
		});
	}
	return spots;
}

/** How far a layer moves up for this scroll: it wraps, so the pattern never runs out. */
export function shift(scroll: number, layer: number): number {
	return -((scroll * SPEEDS[layer]) % TILE);
}

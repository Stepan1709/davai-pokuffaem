import { describe, expect, it } from 'vitest';
import { energy, nutrient, times } from './format.js';

describe('nutrition numbers', () => {
	it('shows calories whole', () => {
		expect(energy(352.4)).toBe('352');
		expect(energy(1057.6)).toBe('1\u00a0058');
	});
	it('shows protein, fat and carbohydrates to one decimal', () => {
		expect(nutrient(12.27)).toBe('12,3');
		expect(nutrient(12.6)).toBe('12,6');
		expect(nutrient(3)).toBe('3');
	});
});

describe('how many times', () => {
	it('agrees the word with the number', () => {
		expect([1, 2, 5, 12, 21, 24, 111, 113].map(times)).toEqual([
			'1 раз', '2 раза', '5 раз', '12 раз', '21 раз', '24 раза', '111 раз', '113 раз'
		]);
	});
});

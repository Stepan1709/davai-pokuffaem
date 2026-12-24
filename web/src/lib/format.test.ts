import { describe, expect, it } from 'vitest';
import { dishes, energy, nutrient, perDay, soon, times } from './format.js';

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

describe('cooking', () => {
	it('says when a dish can be marked again', () => {
		const now = new Date('2026-12-24T10:00:00Z');
		expect(soon('2026-12-24T19:15:00Z', now)).toBe('в 22:15');
		expect(soon('2026-12-24T21:30:00Z', now)).toBe('завтра в 00:30');
	});
	it('does not call a rare cook a zero', () => {
		expect(perDay(1.5)).toBe('1,5');
		expect(perDay(0)).toBe('меньше 0,1');
	});
});

describe('words after a number', () => {
	it('agree with it', () => {
		expect([1, 2, 5, 11, 12, 21, 104].map(dishes)).toEqual(['1 блюдо', '2 блюда', '5 блюд', '11 блюд', '12 блюд', '21 блюдо', '104 блюда']);
	});
});

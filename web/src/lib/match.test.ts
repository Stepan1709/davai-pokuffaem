import { describe, expect, it } from 'vitest';
import { level, missing, next } from './match.js';

describe('how well a recipe suits', () => {
	it('is great from 70, low below 40, and nothing at 0', () => {
		expect([0, 1, 39, 40, 69, 70, 99].map(level)).toEqual(['none', 'low', 'low', 'fair', 'fair', 'great', 'great']);
	});
	it('asks a newcomer for the marks that are missing', () => {
		expect([1, 3, 5].map(missing)).toEqual(['Отметьте ещё 1 блюдо', 'Отметьте ещё 3 блюда', 'Отметьте ещё 5 блюд']);
	});
	it('goes round: liked, not liked, unmarked', () => {
		expect([0, 1, -1].map(next)).toEqual([1, -1, 0]);
	});
});

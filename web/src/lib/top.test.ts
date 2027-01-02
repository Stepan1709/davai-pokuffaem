import { describe, expect, it } from 'vitest';
import { placeWords } from './top.js';

describe('the top of dishes', () => {
	it('tells the place a dish has got', () => {
		expect(placeWords({ slug: null, title: null, group: 'desserts', place: 3, points: 8.5 })).toBe('3-е место в вашем топе десертов, 8,5 из 10');
	});
	it('says nothing of a dish that was put off', () => {
		expect(placeWords({ slug: null, title: null, group: null, place: null, points: null })).toBe('');
	});
});

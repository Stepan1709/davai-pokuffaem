import { describe, expect, it } from 'vitest';
import { active, address, folding, joined, moreAddress } from './catalog.js';

describe('catalog address', () => {
	it('keeps only the filled fields', () => {
		const form = new FormData();
		form.append('q', ' суп ');
		form.append('cuisine', '');
		form.append('have', 'Рис; Молоко');
		expect(address(form)).toBe('/catalog?q=%D1%81%D1%83%D0%BF&have=%D0%A0%D0%B8%D1%81%3B+%D0%9C%D0%BE%D0%BB%D0%BE%D0%BA%D0%BE');
	});

	it('is the bare catalog when nothing is chosen', () => {
		const form = new FormData();
		form.append('q', '');
		expect(address(form)).toBe('/catalog');
	});
});

describe('active filters', () => {
	const none = {
		cuisine: '', dish_type: '', difficulty: '', sporty: false, diet: '', without: '', max_minutes: null,
		ranges: { kcal_min: null, kcal_max: null }, have: '', exclude: ''
	};

	it('counts nothing for an empty search', () => {
		expect(active(none)).toBe(0);
	});

	it('counts the sporty filter', () => {
		expect(active({ ...none, sporty: true })).toBe(1);
	});

	it('counts every filter that is set', () => {
		expect(active({ ...none, cuisine: 'russian', max_minutes: 30, ranges: { kcal_min: 100, kcal_max: null }, have: 'Рис' })).toBe(4);
	});
});

describe('folded filters', () => {
	it('come from the cookie the page wrote, and are unknown without it', () => {
		expect(folding('closed')).toBe('closed');
		expect(folding('open')).toBe('open');
		expect(folding(undefined)).toBeNull();
		expect(folding('anything')).toBeNull();
	});
});

describe('show more', () => {
	const card = (slug: string) => ({ slug });
	it('adds the next cards after those already shown', () => {
		expect(joined([card('a'), card('b')], [card('c')]).map((c) => c.slug)).toEqual(['a', 'b', 'c']);
	});
	it('does not show twice a recipe that moved to the next page meanwhile', () => {
		expect(joined([card('a'), card('b')], [card('b'), card('c')]).map((c) => c.slug)).toEqual(['a', 'b', 'c']);
	});
	it('asks the site for the next cards with the same filters', () => {
		expect(moreAddress('/catalog?q=%D1%81%D1%83%D0%BF&page=2')).toBe('/catalog/more?q=%D1%81%D1%83%D0%BF&page=2');
	});
});

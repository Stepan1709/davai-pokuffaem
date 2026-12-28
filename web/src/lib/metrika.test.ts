import { describe, expect, it } from 'vitest';
import { clean, goal, mode, mustReload, openings, parseChoice, parseId, sent } from './metrika.js';

const at = (path: string) => new URL('https://site.test' + path);

describe('where the counter may be', () => {
	it('records public pages and only counts one\'s own', () => {
		for (const route of ['/', '/catalog', '/recipe/[slug]', '/cook/[slug]', '/feed']) expect(mode(route, at('/x'))).toBe('full');
		for (const route of ['/auth/login', '/my/shopping', '/boards/[id]', '/favorites']) expect(mode(route, at('/x'))).toBe('quiet');
	});
	it('is not on private pages, on pages with a secret in the address and on pages nobody thought of', () => {
		for (const route of [
			'/profile', '/account', '/settings', '/admin', '/admin/users', '/my/notifications', '/collections/birthday',
			'/boards/join/[token]', '/year/[token]', '/auth/reset', '/auth/external/[provider]/callback', '/something/new', null
		])
			expect(mode(route, at('/x')), String(route)).toBe('none');
		expect(mode('/auth/confirm', at('/auth/confirm?token=abc'))).toBe('none');
		expect(mode('/auth/confirm', at('/auth/confirm?done=1'))).toBe('quiet');
	});
});

describe('what is told', () => {
	it('the address without what was typed, with the marks of an advertisement', () => {
		expect(clean(at('/catalog?q=борщ&exclude=арахис&utm_source=direct&yclid=5#x'))).toBe('https://site.test/catalog?utm_source=direct&yclid=5');
		expect(clean(at('/feed?tab=popular'))).toBe('https://site.test/feed');
	});
	it('which filters are used, never what was chosen', () => {
		const goals = openings('/catalog', at('/catalog?q=суп&diet=vegan&exclude=арахис&kcal_max=300'));
		expect(goals).toEqual([['search'], ['filter', { name: 'diet' }], ['filter', { name: 'exclude' }], ['filter', { name: 'nutrition' }]]);
		expect(JSON.stringify(goals)).not.toMatch(/суп|vegan|арахис|300/);
	});
	it('what a page and a form mean', () => {
		expect(openings('/my/recipes', at('/my/recipes?sent=published'))).toEqual([['recipe_published']]);
		expect(openings('/my/recipes', at('/my/recipes'))).toEqual([]);
		expect(sent('/recipe/[slug]', '?/keep')).toBe('favorite');
		expect(sent('/posts/new', null)).toBe('post_send');
		expect(sent('/profile', '?/save')).toBeUndefined();
		expect(sent('/recipe/[slug]', '?/drop')).toBeUndefined();
	});
});

describe('without a number or a consent', () => {
	it('reads only what makes sense', () => {
		expect([undefined, '', 'abc', '12<', '12345678'].map(parseId)).toEqual([null, null, null, null, '12345678']);
		expect([undefined, 'yes', 'no', 'maybe'].map(parseChoice)).toEqual([null, 'yes', 'no', null]);
	});
	it('does nothing', () => {
		expect(() => goal('favorite')).not.toThrow();
		expect(mustReload('/profile', at('/profile'))).toBe(false);
	});
});

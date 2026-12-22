import { describe, expect, it } from 'vitest';
import { inPlace, samePage } from './inplace.js';

describe('forms sent without reloading the page', () => {
	it('takes a post to an action of the page itself', () => {
		expect(inPlace('post', '?/like')).toBe(true);
		expect(inPlace('POST', null)).toBe(true);
		expect(inPlace('post', '')).toBe(true);
	});
	it('leaves a search, an endpoint and another page to the browser', () => {
		expect(inPlace('get', '?/like')).toBe(false);
		expect(inPlace('post', '/logout')).toBe(false);
		expect(inPlace('post', '/theme')).toBe(false);
	});
	it('stays on the page when the answer leads back to it', () => {
		const here = new URL('http://site/recipe/kasha?servings=2#talk');
		expect(samePage(new URL('http://site/recipe/kasha#comment-5'), here)).toBe(true);
		expect(samePage(new URL('http://site/my/recipes'), here)).toBe(false);
		// The same address with a slash at the end, as the server writes it.
		expect(samePage(new URL('http://site/recipe/kasha/'), here)).toBe(true);
	});
});

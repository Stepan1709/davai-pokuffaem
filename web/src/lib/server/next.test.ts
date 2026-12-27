import type { Cookies } from '@sveltejs/kit';
import { describe, expect, it } from 'vitest';
import { peekNext, rememberNext, takeNext } from './next.js';
import { localPath } from './page.js';

function jar(): Cookies {
	const kept = new Map<string, string>();
	return {
		get: (name: string) => kept.get(name),
		set: (name: string, value: string) => void kept.set(name, value),
		delete: (name: string) => void kept.delete(name)
	} as unknown as Cookies;
}
const at = (query: string) => new URL('http://site.test/auth/register' + query);

describe('an address to come back to', () => {
	it('is only within the site', () => {
		expect(localPath('/boards/join/abc?x=1')).toBe('/boards/join/abc?x=1');
		for (const bad of ['//evil.test', '/\\\\evil.test', '/\\evil.test', 'https://evil.test', 'evil', '', null]) expect(localPath(bad)).toBe('/');
	});
	it('is kept through the pages of a registration and used once', () => {
		const cookies = jar();
		expect(rememberNext(cookies, at('?next=/boards/join/abc'))).toBe('/boards/join/abc');
		expect(rememberNext(cookies, at(''))).toBe('');
		expect(peekNext(cookies)).toBe('/boards/join/abc');
		expect(takeNext(cookies)).toBe('/boards/join/abc');
		expect(takeNext(cookies)).toBe('/');
	});
	it('does not keep an address of another site', () => {
		const cookies = jar();
		rememberNext(cookies, at('?next=//evil.test'));
		expect(peekNext(cookies)).toBe('/');
	});
});

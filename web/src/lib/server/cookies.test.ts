import { describe, expect, it } from 'vitest';
import { applyToJar, cookieHeader, parseCookieHeader, parseSetCookie } from './cookies';

describe('Set-Cookie of the API', () => {
	it('reads the session cookie with all its flags', () => {
		const cookie = parseSetCookie(
			'session=abc-_123; HttpOnly; Max-Age=2592000; Path=/; SameSite=lax; Secure'
		);
		expect(cookie).toEqual({
			name: 'session',
			value: 'abc-_123',
			path: '/',
			maxAge: 2592000,
			httpOnly: true,
			secure: true,
			sameSite: 'lax'
		});
	});

	it('keeps an equals sign inside the value', () => {
		expect(parseSetCookie('a=b=c; Path=/x')?.value).toBe('b=c');
	});

	it('refuses what is not a cookie', () => {
		expect(parseSetCookie('')).toBeNull();
		expect(parseSetCookie('=x')).toBeNull();
		expect(parseSetCookie('novalue')).toBeNull();
	});

	it('ignores a SameSite it does not know', () => {
		expect(parseSetCookie('a=b; SameSite=weird')?.sameSite).toBeUndefined();
	});
});

describe('the cookies of the next call', () => {
	it('round-trips the header of the browser', () => {
		const jar = parseCookieHeader('session=1; theme=dark');
		expect(cookieHeader(jar)).toBe('session=1; theme=dark');
		expect(parseCookieHeader(null).size).toBe(0);
	});

	it('takes a new value and drops a deleted cookie', () => {
		const jar = parseCookieHeader('session=old');
		applyToJar(jar, parseSetCookie('session=new; Path=/')!);
		expect(jar.get('session')).toBe('new');
		applyToJar(jar, parseSetCookie('session=; Max-Age=0; Path=/')!);
		expect(jar.has('session')).toBe(false);
	});
});

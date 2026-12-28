import { describe, expect, it } from 'vitest';
import { letMetrika, secure, TOKEN_PAGE } from './headers.js';

describe('headers of every page', () => {
	it('forbids frames and guessing of types', () => {
		const headers = new Headers();
		secure(headers);
		expect(headers.get('x-frame-options')).toBe('DENY');
		expect(headers.get('x-content-type-options')).toBe('nosniff');
	});
	it('keeps the stricter rule of a page with a token', () => {
		const headers = new Headers(TOKEN_PAGE);
		secure(headers);
		expect(headers.get('referrer-policy')).toBe('strict-origin');
	});
});

describe('with a number of Metrica', () => {
	const page = () => {
		const headers = new Headers({ 'content-security-policy': "script-src 'self' 'nonce-x'; object-src 'none'; frame-ancestors 'none'" });
		secure(headers);
		return headers;
	};
	it('its script may run, and nobody may show a private page', () => {
		const headers = page();
		letMetrika(headers, false);
		expect(headers.get('content-security-policy')).toMatch(/script-src 'self' 'nonce-x' https:\/\/mc\.yandex\.ru [^;]*; object-src 'none'; frame-ancestors 'none'$/);
		expect(headers.get('x-frame-options')).toBe('DENY');
	});
	it('only Metrica may show a public one', () => {
		const headers = page();
		letMetrika(headers, true);
		const frames = headers.get('content-security-policy')!.split('frame-ancestors ')[1].split(' ');
		expect(frames).toContain('https://metrika.yandex.ru');
		expect(frames.every((one) => /^https:\/\/metri[kc]a\.(yandex(\.ru|\.com)?|ya\.ru)$/.test(one))).toBe(true);
		expect(headers.get('x-frame-options')).toBeNull();
	});
});

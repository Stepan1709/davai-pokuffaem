import { describe, expect, it } from 'vitest';
import { secure } from './headers.js';

describe('headers of every page', () => {
	it('forbids frames and guessing of types', () => {
		const headers = new Headers();
		secure(headers);
		expect(headers.get('x-frame-options')).toBe('DENY');
		expect(headers.get('x-content-type-options')).toBe('nosniff');
	});
	it('keeps the stricter rule of a page with a token', () => {
		const headers = new Headers({ 'referrer-policy': 'no-referrer' });
		secure(headers);
		expect(headers.get('referrer-policy')).toBe('no-referrer');
	});
});

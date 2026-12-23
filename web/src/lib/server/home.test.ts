import { describe, expect, it } from 'vitest';
import { homeAddress } from './home.js';

const url = new URL('http://localhost:8000/catalog?q=1');

describe('the other names of this machine', () => {
	it('lead to the one the site is set up for', () => {
		expect(homeAddress(url, '127.0.0.1:8000')).toBe('http://localhost:8000/catalog?q=1');
		expect(homeAddress(url, '[::1]:8000')).toBe('http://localhost:8000/catalog?q=1');
	});
	it('leave the right one alone', () => {
		expect(homeAddress(url, 'localhost:8000')).toBeUndefined();
		expect(homeAddress(url, null)).toBeUndefined();
	});
	it('do nothing on a real domain', () => {
		expect(homeAddress(url, 'example.com')).toBeUndefined();
		expect(homeAddress(new URL('https://example.com/'), '127.0.0.1:8000')).toBeUndefined();
	});
});

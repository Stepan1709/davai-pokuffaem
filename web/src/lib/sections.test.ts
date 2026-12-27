import { describe, expect, it } from 'vitest';
import { section } from './sections.js';

describe('the section of the site one is in', () => {
	it('is the page of the section itself, whatever is asked of it', () => {
		expect(section('/catalog?cuisine=german')).toBe('/catalog');
		expect(section('/feed?tab=popular')).toBe('/feed');
		expect(section('/people')).toBe('/people');
	});
	it('covers what is opened from it', () => {
		expect(section('/collections/week')).toBe('/collections');
		expect(section('/challenges/3')).toBe('/challenges');
		expect(section('/recipe/borsch/')).toBe('/catalog');
		expect(section('/posts/12')).toBe('/feed');
	});
	it('tells one’s own page from the pages of others', () => {
		expect(section('/u/masha', 'masha')).toBe('/profile');
		expect(section('/u/masha/followers', 'masha')).toBe('/profile');
		expect(section('/u/masha2', 'masha')).toBe('/people');
		expect(section('/u/masha')).toBe('/people');
	});
	it('is the profile for everything in its menu', () => {
		for (const path of ['/my/recipes', '/favorites', '/settings', '/profile', '/admin/users', '/ingredients/propose', '/boards/3'])
			expect(section(path, 'masha')).toBe('/profile');
	});
	it('is none on the main page and for a mere likeness of names', () => {
		expect(section('/')).toBe('');
		expect(section('/catalogue')).toBe('');
		expect(section('/auth/login')).toBe('');
	});
});

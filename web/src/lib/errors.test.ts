import { describe, expect, it } from 'vitest';
import { notFound } from './errors.js';

describe('the not found page', () => {
	it('speaks of a recipe, a person or a post only where the address is one', () => {
		expect(notFound('/recipe/kasha/')).toContain('рецепт');
		expect(notFound('/u/anna')).toContain('профил');
		expect(notFound('/p/5')).toContain('пост');
	});
	it('says nothing of recipes for another address', () => {
		expect(notFound('/my/settings')).not.toContain('рецепт');
	});
});

import { describe, expect, it } from 'vitest';
import { matches } from './find.js';

describe('finding a recipe of one’s own by its title', () => {
	it('ignores case, spaces around and the dots over ё', () => {
		expect(matches('Блины на молоке', '  БЛИН ')).toBe(true);
		expect(matches('Запечённый лосось', 'запеченный')).toBe(true);
		expect(matches('Ёжики', 'еж')).toBe(true);
	});
	it('keeps everything for an empty query and drops what does not match', () => {
		expect(matches('Суп', '')).toBe(true);
		expect(matches('Суп', 'каша')).toBe(false);
	});
});

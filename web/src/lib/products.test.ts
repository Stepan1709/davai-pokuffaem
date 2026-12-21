import { describe, expect, it } from 'vitest';
import { add, joined, parse, remove } from './products';

describe('product lists of the catalog', () => {
	it('read what is in the address and write it back', () => {
		expect(parse('рис\nКурица; рис, ')).toEqual(['рис', 'Курица']);
		expect(joined(['Рис', 'Курица'])).toBe('Рис; Курица');
		expect(parse(joined(['Рис', 'Курица']))).toEqual(['Рис', 'Курица']);
	});

	it('add a product once, whatever the case and ё', () => {
		const once = add({ have: [], exclude: [] }, 'have', 'Мёд');
		expect(add(once.lists, 'have', 'мед').lists.have).toEqual(['Мёд']);
		expect(once.warning).toBe('');
	});

	it('do not add to what is at hand a product that is excluded, and say why', () => {
		const result = add({ have: ['Рис'], exclude: ['Молоко'] }, 'have', 'молоко');
		expect(result.lists).toEqual({ have: ['Рис'], exclude: ['Молоко'] });
		expect(result.warning).toContain('Молоко');
	});

	it('take a product out of what is at hand when it gets excluded', () => {
		const result = add({ have: ['Рис', 'Молоко'], exclude: [] }, 'exclude', 'Молоко');
		expect(result.lists).toEqual({ have: ['Рис'], exclude: ['Молоко'] });
		expect(result.warning).toContain('Молоко');
	});

	it('remove a product by its cross', () => {
		expect(remove({ have: ['Рис', 'Мёд'], exclude: [] }, 'have', 'мед')).toEqual({ have: ['Рис'], exclude: [] });
	});
});

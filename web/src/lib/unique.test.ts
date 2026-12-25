import { describe, expect, it } from 'vitest';
import { unique } from './unique.js';

describe('a list put together from pages', () => {
	it('shows what came twice once, where it stood first', () => {
		const fresh = [{ id: 3 }, { id: 1 }];
		// Loaded before the page was opened anew, when the order was another.
		const kept = [{ id: 1 }, { id: 2 }, { id: 3 }];
		expect(unique([...fresh, ...kept], (item) => String(item.id)).map((item) => item.id)).toEqual([3, 1, 2]);
	});
});

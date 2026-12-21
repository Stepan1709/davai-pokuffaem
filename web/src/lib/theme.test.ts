import { describe, expect, it } from 'vitest';
import { nextTheme, parseTheme } from './theme';

describe('theme', () => {
	it('accepts only the two themes, anything else follows the system', () => {
		expect(parseTheme('dark')).toBe('dark');
		expect(parseTheme('light')).toBe('light');
		for (const odd of [undefined, null, '', 'blue', 'DARK', '"><script>'])
			expect(parseTheme(odd)).toBe('auto');
	});

	it('toggles from what is shown, also when the system decides', () => {
		expect(nextTheme('light', true)).toBe('dark');
		expect(nextTheme('dark', false)).toBe('light');
		expect(nextTheme('auto', true)).toBe('light');
		expect(nextTheme('auto', false)).toBe('dark');
	});
});

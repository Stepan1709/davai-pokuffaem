/** "auto" follows the system; the cookie holds only a choice made by the visitor. */
export type Theme = 'light' | 'dark' | 'auto';

export const THEME_COOKIE = 'theme';

export function parseTheme(value: string | undefined | null): Theme {
	return value === 'light' || value === 'dark' ? value : 'auto';
}

/** Where a toggle from the current choice leads, given what the system prefers. */
export function nextTheme(current: Theme, systemDark: boolean): 'light' | 'dark' {
	const shown = current === 'auto' ? (systemDark ? 'dark' : 'light') : current;
	return shown === 'dark' ? 'light' : 'dark';
}

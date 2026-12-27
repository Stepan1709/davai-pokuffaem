/** What belongs to each section of the header, by the beginning of the address. */
const PLACES: Record<string, string[]> = {
	'/feed': ['feed', 'posts'],
	'/catalog': ['catalog', 'recipe'],
	'/collections': ['collections'],
	'/challenges': ['challenges'],
	'/people': ['people', 'u'],
	'/profile': ['profile', 'my', 'favorites', 'settings', 'account', 'ingredients', 'boards', 'admin']
};

/** The section that the address belongs to, or '' when it is in none. */
export function section(path: string, handle?: string): string {
	const [first, second] = path.split(/[?#]/)[0].split('/').filter(Boolean);
	if (first === 'u' && handle && second === handle) return '/profile';
	return Object.keys(PLACES).find((key) => PLACES[key].includes(first)) ?? '';
}

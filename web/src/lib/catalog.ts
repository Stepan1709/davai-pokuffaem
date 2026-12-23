/** The address of a catalog search: only the fields that are filled in, in a fixed order. */
export function address(form: FormData): string {
	const params = new URLSearchParams();
	for (const [key, value] of form) {
		if (typeof value === 'string' && value.trim() !== '') params.append(key, value.trim());
	}
	const search = params.toString();
	return search ? `/catalog?${search}` : '/catalog';
}

type Query = {
	cuisine: string;
	dish_type: string;
	difficulty: string;
	sporty: boolean;
	diet: string;
	without: string;
	max_minutes: number | null;
	ranges: Record<string, number | null>;
	have: string;
	exclude: string;
};

/** How many filters are set, to show on the folded panel. The text query is always in sight. */
export function active(query: Query): number {
	const plain = [query.cuisine, query.dish_type, query.difficulty, query.diet, query.without];
	return (
		plain.filter(Boolean).length +
		(query.sporty ? 1 : 0) +
		(query.max_minutes !== null ? 1 : 0) +
		Object.values(query.ranges).filter((value) => value !== null).length +
		(query.have ? 1 : 0) +
		(query.exclude ? 1 : 0)
	);
}

/** The cookie the catalog writes when its filters are folded or unfolded. */
export const FOLD_COOKIE = 'catalog_filters';

/** The folded state the page remembered; null before scripts ever ran on it. */
export function folding(value: string | undefined): 'open' | 'closed' | null {
	return value === 'open' || value === 'closed' ? value : null;
}

/** The cards shown so far and the next ones; a recipe that moved to the next page is shown once. */
export function joined<T extends { slug: string }>(shown: T[], next: T[]): T[] {
	const seen = new Set(shown.map((card) => card.slug));
	return [...shown, ...next.filter((card) => !seen.has(card.slug))];
}

/** Where the page asks for the next cards of the catalog address it was given. */
export function moreAddress(next: string): string {
	return '/catalog/more' + next.slice(next.indexOf('?'));
}

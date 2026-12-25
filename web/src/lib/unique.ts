/** Each thing once, in its first place: pages of a list that changes meanwhile may overlap. */
export function unique<T>(items: T[], keyOf: (item: T) => string): T[] {
	const known = new Set<string>();
	return items.filter((item) => {
		const key = keyOf(item);
		return known.has(key) ? false : known.add(key);
	});
}

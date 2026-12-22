/** The two product lists of the catalog: what is at hand and what must not be in a dish. */

export type Lists = { have: string[]; exclude: string[] };
export type Which = keyof Lists;

const key = (name: string) => name.trim().toLowerCase().replaceAll('ё', 'е');
const has = (list: string[], name: string) => list.some((item) => key(item) === key(name));
const without = (list: string[], name: string) => list.filter((item) => key(item) !== key(name));

/** Names from the address: one per line or separated by commas and semicolons. */
export function parse(value: string): string[] {
	const names: string[] = [];
	for (const part of value.split(/[\n,;]+/)) {
		const name = part.trim();
		if (name && !has(names, name)) names.push(name);
	}
	return names;
}

export const joined = (names: string[]) => names.join('; ');

/** A product can be in one list only: an excluded product is never counted as at hand. */
export function add(lists: Lists, which: Which, name: string): { lists: Lists; warning: string } {
	name = name.trim();
	if (!name || has(lists[which], name)) return { lists, warning: '' };
	if (which === 'have' && has(lists.exclude, name)) {
		const listed = lists.exclude.find((item) => key(item) === key(name)) ?? name;
		return { lists, warning: `«${listed}» в списке «Без этих продуктов», поэтому в «Что есть» он не добавлен.` };
	}
	if (which === 'exclude' && has(lists.have, name)) {
		return {
			lists: { have: without(lists.have, name), exclude: [...lists.exclude, name] },
			warning: `«${name}» убран из «Что есть»: вы указали готовить без него.`
		};
	}
	return { lists: { ...lists, [which]: [...lists[which], name] }, warning: '' };
}

export function remove(lists: Lists, which: Which, name: string): Lists {
	return { ...lists, [which]: without(lists[which], name) };
}

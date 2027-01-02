/**
 * Yandex Metrica: what is used, what is not, and where people stumble. It runs only when its
 * number is set and the visitor has agreed; without either every call here does nothing.
 *
 * Pages are of three kinds. "full": public pages, with the replay of a visit and the maps of
 * clicks and links. "quiet": one's own lists and signing in, only that such a page was opened and
 * what was done there. "none": the questionnaire, the account, the administration, addresses that
 * open something by themselves; the counter is not on the page at all. A page that is not named
 * here is "none", so that a new one is private until someone decides otherwise.
 */
export type Mode = 'full' | 'quiet' | 'none';
export type Choice = 'yes' | 'no' | null;

export const CHOICE_COOKIE = 'analytics';
const YEAR = 60 * 60 * 24 * 365;

const FULL = new Set([
	'/', '/catalog', '/challenges', '/challenges/[id]', '/collections', '/collections/[id]', '/collections/week',
	'/cook/[slug]', '/feed', '/feedback', '/p/[id]', '/people', '/policy', '/posts/new', '/recipe/[slug]', '/u/[handle]'
]);
const QUIET = new Set([
	'/auth/confirm', '/auth/login', '/auth/pending', '/auth/register', '/boards/[id]', '/boards/[id]/shopping',
	'/favorites', '/ingredients/propose', '/my/boards', '/my/recipes', '/my/recipes/[id]/edit', '/my/shopping',
	'/my/goal', '/my/plan', '/my/stats', '/my/taste', '/my/top', '/my/together', '/my/year'
]);

export function mode(route: string | null | undefined, url: URL): Mode {
	if (!route || url.searchParams.has('token')) return 'none';
	return FULL.has(route) ? 'full' : QUIET.has(route) ? 'quiet' : 'none';
}

export const parseId = (value: string | undefined): string | null => (/^[0-9]{1,12}$/.test(value ?? '') ? value! : null);
export const parseChoice = (value: string | undefined): Choice => (value === 'yes' || value === 'no' ? value : null);

/** The address as Metrica is told it: without what was typed or chosen, but with the marks of an advertisement. */
export function clean(url: URL): string {
	const kept = new URLSearchParams();
	for (const [key, value] of url.searchParams) if (/^(utm_[a-z]+|yclid|ysclid)$/.test(key)) kept.append(key, value);
	const query = kept.toString();
	return url.origin + url.pathname + (query ? `?${query}` : '');
}

const FILTERS = ['cuisine', 'dish_type', 'difficulty', 'diet', 'without', 'max_minutes', 'sporty', 'exclude', 'sort'];
export type Goal = [name: string, params?: Record<string, string | number>];

/** What opening a page means by itself. */
export function openings(route: string | null, url: URL): Goal[] {
	const get = (key: string) => url.searchParams.get(key) ?? '';
	switch (route) {
		case '/auth/register':
			return [['register_open']];
		case '/auth/confirm':
			return get('done') ? [['email_confirmed']] : [];
		case '/recipe/[slug]':
			return [['recipe_open']];
		case '/cook/[slug]':
			return [['cook_start']];
		case '/catalog': {
			const found: Goal[] = [];
			if (get('q')) found.push(['search']);
			if (get('have')) found.push(['search_by_products']);
			// Which filters, never what was chosen in them.
			for (const name of FILTERS) if (get(name)) found.push(['filter', { name }]);
			if (/[?&](kcal|protein|fat|carbs)_(min|max)=[0-9]/.test(url.search)) found.push(['filter', { name: 'nutrition' }]);
			return found;
		}
		case '/feed':
			return [['feed_tab', { tab: get('tab') || 'all' }]];
		case '/my/recipes':
			return get('sent') === 'published' ? [['recipe_published']] : [];
		case '/my/recipes/[id]/edit':
			return get('sent') === 'returned' ? [['recipe_returned']] : [];
		case '/my/year':
			return [['year_open']];
		case '/challenges/[id]':
			return [['challenge_open']];
		default:
			return [];
	}
}

/** What sending a form means: by its page and its action. */
const SENT: Record<string, string> = {
	'/auth/register ?/register': 'register_send',
	'/recipe/[slug] ?/keep': 'favorite',
	'/recipe/[slug] ?/buy': 'shopping_add',
	'/recipe/[slug] ?/comment': 'comment',
	'/recipe/[slug] ?/snapAdd': 'cooked_photo',
	'/p/[id] ?/comment': 'comment',
	'/u/[handle] ?/follow': 'follow',
	'/u/[handle] ?/together': 'streak_invite',
	'/my/together ?/invite': 'streak_invite',
	'/my/together ?/accept': 'streak_start',
	'/my/goal ?/put': 'goal_set',
	'/my/plan ?/fill': 'plan_fill',
	'/my/plan ?/copy': 'plan_copy',
	'/my/plan ?/collect': 'plan_collect',
	'/my/recipes ?/create': 'recipe_new',
	'/my/boards ?/create': 'board_new',
	'/my/boards ?/accept': 'board_join',
	'/my/taste ': 'taste_save',
	'/my/top ?/share': 'top_share',
	'/posts/new ': 'post_send'
};
export const sent = (route: string | null, action: string | null): string | undefined =>
	SENT[`${route ?? ''} ${(action ?? '').split('&')[0]}`];

type Ym = ((...args: unknown[]) => void) & { a?: unknown[]; l?: number };
type Place = Window & { ym?: Ym };

let running: { id: string; mode: Mode } | null = null;

function call(method: string, ...args: unknown[]): void {
	if (running) (window as Place).ym?.(Number(running.id), method, ...args);
}

function start(id: string, kind: Mode): void {
	const place = window as Place;
	if (!place.ym) {
		// Calls made before the script has come wait in this list: so the script expects them.
		const queue: Ym = (...args: unknown[]) => void (queue.a ??= []).push(args);
		queue.l = Date.now();
		place.ym = queue;
		const script = document.createElement('script');
		script.async = true;
		script.src = 'https://mc.yandex.ru/metrika/tag.js';
		document.head.append(script);
	}
	running = { id, mode: kind };
	const full = kind === 'full';
	call('init', { defer: true, accurateTrackBounce: true, webvisor: full, clickmap: full, trackLinks: full });
}

/** A page was opened. Its title is told only for public pages: a board has a name of its own. */
export function visit(id: string, route: string | null, url: URL, from: URL | null): void {
	const kind = mode(route, url);
	if (kind === 'none' || (running && running.mode !== kind)) return;
	if (!running) start(id, kind);
	const title = kind === 'full' ? document.title : (route ?? '');
	const before = from && mode(route, from) !== 'none' ? clean(from) : undefined;
	call('hit', clean(url), { title, ...(before ? { referer: before } : {}) });
	for (const [name, params] of openings(route, url)) goal(name, params);
}

/** Something people do was done. Nothing happens when the counter is not on the page. */
export function goal(name: string, params?: Record<string, string | number>): void {
	call('reachGoal', name, ...(params ? [params] : []));
}

/** The counter is on and may not go on to such a page as it is: the page has to be loaded anew. */
export const mustReload = (route: string | null, url: URL): boolean => running !== null && running.mode !== mode(route, url);

export function stop(): void {
	call('destruct');
	running = null;
}

/** Writes the choice down. Taken back, it also takes away what Metrica has kept in the browser. */
export function choose(choice: 'yes' | 'no'): void {
	document.cookie = `${CHOICE_COOKIE}=${choice}; path=/; max-age=${YEAR}; samesite=lax`;
	if (choice === 'yes') return;
	stop();
	const hosts = location.hostname.split('.').map((_, i, all) => all.slice(i).join('.'));
	for (const name of document.cookie.split(';').map((part) => part.split('=')[0].trim()))
		if (name.startsWith('_ym')) for (const host of ['', ...hosts]) document.cookie = `${name}=; path=/; max-age=0${host ? `; domain=${host}` : ''}`;
	for (const key of Object.keys(localStorage)) if (key.startsWith('_ym')) localStorage.removeItem(key);
}

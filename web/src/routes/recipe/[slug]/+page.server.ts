import type { Actions, PageServerLoad } from './$types';
import { createApi } from '#lib/server/api.js';
import { forward, loadPage } from '#lib/server/page.js';
import { tagged, talkActions } from '#lib/server/talk.js';
import type { Cooked, Face, Gallery, RecipePage, Talk, Fit, Match, Verdict } from '#lib/types.js';

type Data = {
	recipe: RecipePage;
	verdict: Verdict | null;
	match?: Match | null;
	fit?: Fit | null;
	slug: string;
	author: Face | null;
	can_report?: boolean;
	report_reasons?: Record<string, string>;
	kept?: boolean;
	cooked?: Cooked;
	/** For how many servings its products wait in the shopping list. */
	shopping?: number | null;
	confirmed?: boolean;
};

type TalkData = { talk: Talk; comment_reasons: Record<string, string>; own: boolean };

const base = (event: { params: { slug?: string } }) => `/recipe/${encodeURIComponent(event.params.slug ?? '')}`;

export const load: PageServerLoad = async (event) => {
	// The recipe is shared by everyone and cached; its likes and comments are personal.
	const [page, talk, gallery] = await Promise.all([
		loadPage<Data>(event, `${base(event)}/${event.url.search}`),
		createApi(event)
			.get<TalkData>(`${base(event)}/talk`)
			.then((reply) => (reply.status === 200 ? reply.data : null))
			.catch(() => null),
		createApi(event)
			.get<Gallery>(`${base(event)}/snaps`)
			.then((reply) => (reply.status === 200 ? reply.data : null))
			.catch(() => null)
	]);
	return { ...page, talk, gallery };
};

const snap = (action: string) =>
	tagged(
		forward((_event, form) => `/snaps/${/^[0-9]{1,12}$/.exec(String(form.get('snap') ?? ''))?.[0] ?? '0'}/${action}`),
		'snap'
	);

export const actions: Actions = {
	snapAdd: tagged(forward((event) => `${base(event)}/snaps`), 'snap'),
	snapDelete: snap('delete'),
	snapReport: snap('report'),
	...talkActions(base),
	// Only the author sees these two.
	commentsOn: forward((event) => `${base(event)}/comments/on`),
	commentsOff: forward((event) => `${base(event)}/comments/off`),
	report: forward((event) => `/recipe/${encodeURIComponent(event.params.slug ?? '')}/report`),
	buy: forward((event) => `/my/shopping/recipe/${encodeURIComponent(event.params.slug ?? '')}/add`),
	notBuy: forward((event) => `/my/shopping/recipe/${encodeURIComponent(event.params.slug ?? '')}/remove`),
	keep: forward((event) => `/favorites/${encodeURIComponent(event.params.slug ?? '')}/add`),
	drop: forward((event) => `/favorites/${encodeURIComponent(event.params.slug ?? '')}/remove`)
};

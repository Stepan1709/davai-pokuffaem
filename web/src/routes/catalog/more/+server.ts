import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';
import type { Card } from '#lib/types.js';

/** The next cards of a catalog search, for «Показать ещё» to add under those already shown. */
export const GET: RequestHandler = async (event) => {
	const reply = await createApi(event).get<{ found: { cards: Card[] }; next_url: string }>('/catalog' + event.url.search);
	if (reply.status !== 200) return json({ cards: [], next_url: '' }, { status: 502 });
	return json(
		{ cards: reply.data.found.cards, next_url: reply.data.next_url },
		{ headers: { 'cache-control': 'private, no-store' } }
	);
};

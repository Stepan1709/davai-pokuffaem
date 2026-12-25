import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';
import type { Feed } from '#lib/server/feed.js';

/** The next page of the feed, appended by the page itself. */
export const GET: RequestHandler = async (event) => {
	const params = new URLSearchParams();
	for (const name of ['tab', 'sort', 'cursor']) params.set(name, event.url.searchParams.get(name) ?? '');
	const reply = await createApi(event).get<{ feed: Feed }>(`/feed?${params}`);
	return reply.status === 200 ? json(reply.data.feed) : new Response(null, { status: 502 });
};

import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** The next page of photos of those who cooked. */
export const GET: RequestHandler = async (event) => {
	const after = event.url.searchParams.get('after') ?? '';
	const reply = await createApi(event).get(`/recipe/${encodeURIComponent(event.params.slug)}/snaps?${new URLSearchParams({ after })}`);
	return json(reply.data, { status: reply.status, headers: { 'cache-control': 'private, no-store' } });
};

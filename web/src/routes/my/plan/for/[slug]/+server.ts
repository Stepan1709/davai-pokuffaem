import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** The days a recipe can be put on, for the window on its page. */
export const GET: RequestHandler = async (event) => {
	const reply = await createApi(event).get(`/my/plan/days/${encodeURIComponent(event.params.slug)}`);
	return json(reply.data, { status: reply.status, headers: { 'cache-control': 'private, no-store' } });
};

/** Puts the recipe on a day. */
export const POST: RequestHandler = async (event) => {
	const { day, servings } = (await event.request.json().catch(() => ({}))) as { day?: string; servings?: number };
	const reply = await createApi(event).post<{ error?: string }>('/my/plan/add', {
		slug: event.params.slug,
		day: String(day ?? ''),
		servings: String(servings ?? '')
	});
	return json(reply.data ?? {}, { status: reply.status });
};

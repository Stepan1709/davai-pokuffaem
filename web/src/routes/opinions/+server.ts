import type { RequestHandler } from './$types';
import { json } from '@sveltejs/kit';
import { createApi } from '#lib/server/api.js';
import type { Cooked } from '#lib/types.js';

/** «Понравилось?» about a dish one has cooked, told without leaving the page. */
export const POST: RequestHandler = async (event) => {
	const { slug, value } = (await event.request.json().catch(() => ({}))) as { slug?: string; value?: string };
	if (!/^[a-z0-9-]{1,64}$/.test(String(slug))) return new Response(null, { status: 400 });
	const reply = await createApi(event).post<Cooked>(`/cooked/${slug}/opinion`, { value: String(value ?? '') });
	return reply.status === 200 ? json(reply.data) : new Response(null, { status: reply.status });
};

import type { RequestHandler } from './$types';
import { json } from '@sveltejs/kit';
import { createApi } from '#lib/server/api.js';
import type { Cooked } from '#lib/types.js';

/** «Я приготовил», told or taken back without leaving the page; answers with the new state. */
export const POST: RequestHandler = async (event) => {
	const { slug, on } = (await event.request.json().catch(() => ({}))) as { slug?: string; on?: boolean };
	if (!/^[a-z0-9-]{1,64}$/.test(String(slug))) return new Response(null, { status: 400 });
	const reply = await createApi(event).post<Cooked>(`/cooked/${slug}/${on ? 'add' : 'remove'}`);
	return reply.status === 200 ? json(reply.data) : new Response(null, { status: reply.status });
};

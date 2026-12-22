import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** Hints for the product fields of the catalog: names that begin with what was typed. */
export const GET: RequestHandler = async (event) => {
	const q = (event.url.searchParams.get('q') ?? '').slice(0, 100);
	const reply = await createApi(event).get<string[]>(`/api/ingredients/suggest?q=${encodeURIComponent(q)}`);
	return json(reply.status === 200 ? reply.data : []);
};

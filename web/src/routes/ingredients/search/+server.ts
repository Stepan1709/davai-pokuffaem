import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** Hints for the product field of the recipe form. */
export const GET: RequestHandler = async (event) => {
	const q = event.url.searchParams.get('q') ?? '';
	const reply = await createApi(event).get<string[]>(`/ingredients/search?q=${encodeURIComponent(q.slice(0, 100))}`);
	return json(reply.status === 200 ? reply.data : []);
};

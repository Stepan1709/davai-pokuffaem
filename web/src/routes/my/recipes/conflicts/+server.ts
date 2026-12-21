import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** Kinds of variant that the chosen product breaks. */
export const GET: RequestHandler = async (event) => {
	const name = event.url.searchParams.get('name') ?? '';
	const reply = await createApi(event).get<string[]>(`/my/recipes/conflicts?name=${encodeURIComponent(name.slice(0, 100))}`);
	return json(reply.status === 200 ? reply.data : []);
};

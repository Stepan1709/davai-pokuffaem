import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';
import type { FoundRecipe } from '#lib/server/posts.js';

/** Recipes to attach to a post, for the window of the post form. */
export const GET: RequestHandler = async (event) => {
	const q = event.url.searchParams.get('q') ?? '';
	const reply = await createApi(event).get<{ recipes: FoundRecipe[] }>('/posts/recipes?' + new URLSearchParams({ q }));
	if (reply.status !== 200) return json({ recipes: [] }, { status: reply.status === 401 ? 401 : 502 });
	return json(reply.data, { headers: { 'cache-control': 'private, no-store' } });
};

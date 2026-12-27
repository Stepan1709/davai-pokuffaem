import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** The boards of the reader for the window on the page of a recipe. */
export const GET: RequestHandler = async (event) => {
	const reply = await createApi(event).get(`/my/boards/for/${encodeURIComponent(event.params.slug)}`);
	return json(reply.data, { status: reply.status, headers: { 'cache-control': 'private, no-store' } });
};

/** Puts the recipe on a board, or on a new one with this title. */
export const POST: RequestHandler = async (event) => {
	const { board, title } = (await event.request.json().catch(() => ({}))) as { board?: number; title?: string };
	const slug = event.params.slug;
	const reply = await createApi(event).post<{ error?: string }>(
		board ? `/boards/${Number(board)}/add` : '/my/boards',
		board ? { slug } : { slug, title: String(title ?? '') }
	);
	return json(reply.data ?? {}, { status: reply.status });
};

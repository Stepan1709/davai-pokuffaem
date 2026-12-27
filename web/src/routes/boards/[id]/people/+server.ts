import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

const base = (id: string) => `/boards/${encodeURIComponent(id)}`;

/** People to invite, for the window of the board. */
export const GET: RequestHandler = async (event) => {
	const { searchParams } = event.url;
	const query = new URLSearchParams({ q: searchParams.get('q') ?? '', followers: searchParams.get('followers') ?? '0' });
	const reply = await createApi(event).get(`${base(event.params.id)}/people?${query}`);
	return json(reply.data, { status: reply.status, headers: { 'cache-control': 'private, no-store' } });
};

/** Invites one person, or makes the link for everyone. */
export const POST: RequestHandler = async (event) => {
	const { handle, link } = (await event.request.json().catch(() => ({}))) as { handle?: string; link?: boolean };
	const api = createApi(event);
	const reply = link
		? await api.post(`${base(event.params.id)}/link`)
		: await api.post(`${base(event.params.id)}/invite`, { handle: String(handle ?? '') });
	return json(reply.data ?? {}, { status: reply.status });
};

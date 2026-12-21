import { error } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import { createApi } from '#lib/server/api.js';
import type { Home } from '#lib/types.js';

export const load: PageServerLoad = async (event) => {
	const reply = await createApi(event).get<Home>('/api/home');
	if (reply.status !== 200) error(reply.status === 503 ? 503 : 502, 'Не удалось загрузить подборки.');
	// What suits the signed-in person is theirs alone: no shared cache keeps it.
	event.setHeaders({ 'cache-control': 'private, no-store' });
	return { home: reply.data };
};

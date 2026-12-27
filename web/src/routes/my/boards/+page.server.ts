import { redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';
import { createApi } from '#lib/server/api.js';
import { forward, loadPage } from '#lib/server/page.js';
import type { BoardShort } from '#lib/types.js';

type Data = { boards: BoardShort[]; invitations: BoardShort[]; confirmed: boolean };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/my/boards');

const about = (action: string) =>
	forward((_event, form) => `/boards/${encodeURIComponent(String(form.get('id') ?? ''))}/${action}`);

export const actions: Actions = {
	create: async (event) => {
		const form = await event.request.formData();
		const title = String(form.get('title') ?? '');
		const reply = await createApi(event).post<{ id?: number; error?: string }>('/my/boards', { title });
		if (reply.status === 200 && reply.data?.id) redirect(303, `/boards/${reply.data.id}`);
		return { title, error: reply.data?.error ?? 'Не удалось создать доску. Попробуйте ещё раз.' };
	},
	accept: about('accept'),
	decline: about('decline')
};

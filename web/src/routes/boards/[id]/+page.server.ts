import { redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';
import { createApi } from '#lib/server/api.js';
import { forward, loadPage } from '#lib/server/page.js';
import type { BoardPage } from '#lib/types.js';

const base = (event: { params: { id?: string } }) => `/boards/${encodeURIComponent(event.params.id ?? '')}`;
const field = (form: FormData, name: string) => encodeURIComponent(String(form.get(name) ?? ''));

export const load: PageServerLoad = (event) => loadPage<BoardPage>(event, base(event));

const to = (action: string) => forward((event) => `${base(event)}/${action}`);

/** The board is no longer there for this person, so they go to the list of theirs. */
const away = (action: string): Actions[string] => async (event) => {
	const form = await event.request.formData();
	const reply = await createApi(event).post<{ error?: string }>(`${base(event)}/${action}`, { confirm: String(form.get('confirm') ?? '') });
	if (reply.status === 200) redirect(303, '/my/boards');
	return { error: reply.data?.error ?? 'Не получилось, попробуйте ещё раз.' };
};

export const actions: Actions = {
	add: to('add'),
	rename: to('rename'),
	open: to('open'),
	unlink: to('unlink'),
	accept: to('accept'),
	decline: away('decline'),
	leave: away('leave'),
	delete: away('delete'),
	vote: forward((event, form) => `${base(event)}/items/${field(form, 'item')}/vote`),
	remove: forward((event, form) => `${base(event)}/items/${field(form, 'item')}/remove`),
	exclude: forward((event, form) => `${base(event)}/members/${field(form, 'handle')}/remove`)
};

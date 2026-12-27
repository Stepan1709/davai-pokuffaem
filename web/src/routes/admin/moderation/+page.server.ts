import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = {
	reported: { target_type: 'recipe' | 'post' | 'profile' | 'comment' | 'snap'; target_id: number; title: string; link: string; reasons: string[] }[];
};

const target = (form: FormData) =>
	`${encodeURIComponent(String(form.get('type') ?? ''))}/${encodeURIComponent(String(form.get('id') ?? ''))}`;

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/admin/moderation');

export const actions: Actions = {
	restore: forward((_event, form) => `/admin/moderation/reports/${target(form)}/restore`),
	keep: forward((_event, form) => `/admin/moderation/reports/${target(form)}/keep`)
};

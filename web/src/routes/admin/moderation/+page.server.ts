import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = {
	rows: { revision_id: number; title: string; ai_verdict: string | null; submitted_at: string | null; changes_published: boolean }[];
	verdicts: Record<string, string>;
	reported: { recipe_id: number; title: string; reasons: string[] }[];
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/admin/moderation');

export const actions: Actions = {
	restore: forward((_event, form) => `/admin/moderation/reports/${encodeURIComponent(String(form.get('id') ?? ''))}/restore`),
	keep: forward((_event, form) => `/admin/moderation/reports/${encodeURIComponent(String(form.get('id') ?? ''))}/keep`)
};

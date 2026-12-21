import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = { report: { errors: string[] } | null; summary: string; error: string; columns: string[] };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/admin/ingredients/import');

export const actions: Actions = { default: forward('/admin/ingredients/import') };

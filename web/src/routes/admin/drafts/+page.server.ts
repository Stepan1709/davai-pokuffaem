import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

export const load: PageServerLoad = (event) => loadPage<{ enabled: boolean }>(event, '/admin/drafts');

export const actions: Actions = { default: forward('/admin/drafts') };

import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = { roles: Record<string, string>; staff: [string, string][]; error: string | null; saved: boolean };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/admin/users' + event.url.search);

export const actions: Actions = { default: forward('/admin/users') };

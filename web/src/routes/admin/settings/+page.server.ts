import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Setting = { key: string; label: string; default: number | string; minimum?: number; maximum?: number; options?: Record<string, string> };
type Data = { settings: Setting[]; values: Record<string, string | number>; errors: Record<string, string>; saved: boolean };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/admin/settings' + event.url.search);

export const actions: Actions = { default: forward('/admin/settings') };

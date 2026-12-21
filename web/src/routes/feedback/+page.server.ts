import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

export const load: PageServerLoad = async (event) => {
	const sent = event.url.searchParams.has('sent');
	if (sent) return { sent: true, values: { text: '' }, error: '' };
	const data = await loadPage<{ values: { text: string }; error: string }>(event, '/feedback');
	return { sent: false, values: data.values, error: data.error };
};

export const actions: Actions = { default: forward('/feedback') };

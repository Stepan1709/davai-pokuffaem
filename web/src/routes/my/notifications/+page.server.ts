import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';
import type { Face } from '#lib/types.js';

type Data = {
	rows: { id: number; text: string; link: string | null; created_at: string; read: boolean; actor: Face | null }[];
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/my/notifications');

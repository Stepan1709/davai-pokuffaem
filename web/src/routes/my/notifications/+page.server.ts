import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';

type Data = { rows: { id: number; text: string; link: string | null; created_at: string; read_at: string | null }[] };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/my/notifications');

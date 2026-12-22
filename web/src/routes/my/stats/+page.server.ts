import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';

type Bucket = { label: string; followers: number; views: number; likes: number; comments: number };

type Data = { stats: { period: 'week' | 'month' | 'year'; totals: Bucket; buckets: Bucket[] } };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/my/stats' + event.url.search);

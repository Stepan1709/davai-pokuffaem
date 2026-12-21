import type { RequestHandler } from './$types';
import { download } from '#lib/server/download.js';

export const GET: RequestHandler = (event) => download(event, '/admin/ingredients/import/template.csv');

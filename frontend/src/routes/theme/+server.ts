import { redirect } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { parseTheme, THEME_COOKIE } from '#lib/theme.js';

/** The toggle without scripts: a form that sets the cookie and returns to the page. */
export const POST: RequestHandler = async ({ request, cookies, url }) => {
	const form = await request.formData();
	const theme = parseTheme(String(form.get('theme') ?? ''));
	if (theme === 'auto') cookies.delete(THEME_COOKIE, { path: '/' });
	else cookies.set(THEME_COOKIE, theme, { path: '/', maxAge: 60 * 60 * 24 * 365, httpOnly: false, sameSite: 'lax' });
	const back = String(form.get('back') ?? '/');
	redirect(303, back.startsWith('/') && !back.startsWith('//') ? back : '/');
};

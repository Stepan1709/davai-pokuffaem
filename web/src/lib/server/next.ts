/**
 * Where a person was going when they were asked to sign in. It outlives a registration, a letter
 * and a visit to another service, which all end on pages of their own.
 */
import type { Cookies } from '@sveltejs/kit';
import { localPath } from './page';

const COOKIE = 'next';
const DAY = 60 * 60 * 24;

/** Notes the address in `?next=`; without one the note made before stays. */
export function rememberNext(cookies: Cookies, url: URL): string {
	const next = localPath(url.searchParams.get('next'));
	if (next === '/') return '';
	cookies.set(COOKIE, next, { path: '/', maxAge: DAY, httpOnly: true, sameSite: 'lax' });
	return next;
}

/** The noted address, which is then forgotten; '/' when there is none. */
export function takeNext(cookies: Cookies): string {
	const next = localPath(cookies.get(COOKIE));
	if (cookies.get(COOKIE)) cookies.delete(COOKIE, { path: '/' });
	return next;
}

/** The noted address, left as it is. */
export const peekNext = (cookies: Cookies): string => localPath(cookies.get(COOKIE));

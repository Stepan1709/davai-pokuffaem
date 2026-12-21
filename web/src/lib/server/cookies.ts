/** Cookies set by the Python service travel to the browser through the frontend. */

export interface SetCookie {
	name: string;
	value: string;
	path: string;
	maxAge?: number;
	httpOnly: boolean;
	secure: boolean;
	sameSite?: 'lax' | 'strict' | 'none';
}

export function parseSetCookie(header: string): SetCookie | null {
	const [pair, ...attributes] = header.split(';').map((part) => part.trim());
	const at = pair.indexOf('=');
	if (at < 1) return null;
	const cookie: SetCookie = {
		name: pair.slice(0, at),
		value: pair.slice(at + 1),
		path: '/',
		httpOnly: false,
		secure: false
	};
	for (const attribute of attributes) {
		const [rawKey, ...rest] = attribute.split('=');
		const key = rawKey.toLowerCase();
		const value = rest.join('=');
		if (key === 'path') cookie.path = value || '/';
		else if (key === 'max-age' && /^-?\d+$/.test(value)) cookie.maxAge = Number(value);
		else if (key === 'httponly') cookie.httpOnly = true;
		else if (key === 'secure') cookie.secure = true;
		else if (key === 'samesite') {
			const same = value.toLowerCase();
			if (same === 'lax' || same === 'strict' || same === 'none') cookie.sameSite = same;
		}
	}
	return cookie;
}

export function parseCookieHeader(header: string | null): Map<string, string> {
	const jar = new Map<string, string>();
	for (const part of (header ?? '').split(';')) {
		const at = part.indexOf('=');
		if (at > 0) jar.set(part.slice(0, at).trim(), part.slice(at + 1).trim());
	}
	return jar;
}

export function cookieHeader(jar: Map<string, string>): string {
	return [...jar].map(([name, value]) => `${name}=${value}`).join('; ');
}

/** Apply what the API said to the cookies that the next call to it will carry. */
export function applyToJar(jar: Map<string, string>, cookie: SetCookie): void {
	if (cookie.maxAge !== undefined && cookie.maxAge <= 0) jar.delete(cookie.name);
	else jar.set(cookie.name, cookie.value);
}

/** One machine, several names: 127.0.0.1 and [::1] are the localhost the site is set up for. */
const LOOPBACK = ['localhost', '127.0.0.1', '[::1]'];

/**
 * Where to send a reader who opened the site of this machine by its other name, or nothing.
 * The browser takes the names for different sites, and forms sent from the other one are refused.
 * `url` has the address the site is set up for, `host` is what the browser asked for.
 */
export function homeAddress(url: URL, host: string | null): string | undefined {
	if (!host || host === url.host || !LOOPBACK.includes(url.hostname)) return undefined;
	return LOOPBACK.includes(host.replace(/:\d+$/, '')) ? url.href : undefined;
}

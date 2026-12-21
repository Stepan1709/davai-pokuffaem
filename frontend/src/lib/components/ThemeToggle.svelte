<script lang="ts">
	import { nextTheme, THEME_COOKIE, type Theme } from '#lib/theme.js';

	let { theme, back }: { theme: Theme; back: string } = $props();

	// Without scripts the form below does the same on the server (and assumes a light system).
	const fallback = $derived(nextTheme(theme, false));

	function toggle(event: SubmitEvent) {
		event.preventDefault();
		const root = document.documentElement;
		const current = root.dataset.theme as Theme;
		const dark = matchMedia('(prefers-color-scheme: dark)').matches;
		const next = nextTheme(current, dark);
		root.dataset.theme = next;
		document.cookie = `${THEME_COOKIE}=${next}; path=/; max-age=31536000; samesite=lax`;
	}
</script>

<form method="post" action="/theme" onsubmit={toggle}>
	<input type="hidden" name="theme" value={fallback} />
	<input type="hidden" name="back" value={back} />
	<button class="theme-toggle" type="submit" title="Сменить тему" aria-label="Сменить тему">
		<svg class="moon" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5a.6.6 0 0 0-.8-.7A9.5 9.5 0 1 0 21.2 15a.6.6 0 0 0-.7-.8Z" /></svg>
		<svg class="sun" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="12" cy="12" r="4.6" /><g stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 2.5v2.4M12 19.1v2.4M2.5 12h2.4M19.1 12h2.4M5.3 5.3 7 7M17 17l1.7 1.7M5.3 18.7 7 17M17 7l1.7-1.7" /></g></svg>
	</button>
</form>

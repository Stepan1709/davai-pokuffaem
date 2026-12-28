<script lang="ts">
	/** A like: given or taken back at once, the count follows; a guest is sent to sign in. */
	import { goal } from '#lib/metrika.js';
	import { invalidateAll } from '$app/navigation';
	let {
		kind,
		target,
		likes,
		liked,
		signedIn,
		quiet = false,
		refresh = false
	}: {
		kind: 'post' | 'recipe' | 'comment' | 'snap';
		target: string | number;
		likes: number;
		liked: boolean;
		signedIn: boolean;
		/** A small heart without a frame, under a comment; no count while there are no likes. */
		quiet?: boolean;
		/** Load the page data again afterwards, when the same like is shown twice on the page. */
		refresh?: boolean;
	} = $props();

	// The card's own state from now on: the page data is only where it starts.
	let mine = $state(false);
	let count = $state(0);
	$effect.pre(() => {
		mine = liked;
		count = likes;
	});
	let busy = $state(false);
	let failed = $state(false);

	async function toggle() {
		if (busy) return;
		busy = true;
		failed = false;
		const on = !mine;
		// Shown at once; put back if the server says no.
		mine = on;
		count += on ? 1 : -1;
		try {
			const reply = await fetch('/likes', {
				method: 'POST',
				headers: { 'content-type': 'application/json' },
				body: JSON.stringify({ kind, target: String(target), on })
			});
			if (!reply.ok) throw new Error(String(reply.status));
			if (on) goal('like', { kind });
			if (refresh) await invalidateAll();
		} catch {
			mine = !on;
			count += on ? -1 : 1;
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

{#snippet heart(filled: boolean)}
	<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M12 20.5s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.6a4.3 4.3 0 0 1 7.5 2.7c0 5.6-7.5 10.2-7.5 10.2z" fill={filled ? 'currentColor' : 'none'} stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" /></svg>
{/snippet}

{#if signedIn}
	<button
		type="button"
		class={['like-chip', quiet && 'quiet', mine && 'liked']}
		aria-pressed={mine}
		aria-label={mine ? 'Убрать лайк' : 'Нравится'}
		title={failed ? 'Не получилось, попробуйте ещё раз' : mine ? 'Убрать лайк' : 'Нравится'}
		onclick={toggle}
		disabled={busy}
	>
		{@render heart(mine)} {#if count || !quiet}<span>{count}</span>{/if}
	</button>
{:else if !quiet || count}
	<a class={['like-chip', quiet && 'quiet']} href="/auth/login" title="Войдите, чтобы ставить лайки">{@render heart(false)} <span>{count}</span></a>
{/if}

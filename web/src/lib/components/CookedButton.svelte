<script lang="ts">
	/**
	 * «Я приготовил»: at a press the button fills, its tick is drawn and small sparks fly out.
	 * Then it waits: the same dish counts once in twelve hours. CookedNote says until when.
	 */
	import { invalidateAll } from '$app/navigation';
	import { tellCooked } from '#lib/cooked.js';
	import type { Cooked } from '#lib/types.js';

	let {
		slug,
		cooked,
		confirmed,
		next
	}: {
		slug: string;
		cooked?: Cooked;
		confirmed?: boolean;
		/** Where a guest returns after signing in. */
		next: string;
	} = $props();

	const SPARKS = 10;
	let busy = $state(false);
	let failed = $state(false);
	let party = $state(false);
	const done = $derived(busy || !!cooked?.recent);

	async function press() {
		if (done) return;
		// Shown at once; put back if the server says no.
		busy = true;
		failed = false;
		party = true;
		try {
			await tellCooked(slug, true);
			await invalidateAll();
		} catch {
			failed = true;
			party = false;
		} finally {
			busy = false;
		}
	}
</script>

{#snippet tick()}
	<svg class="cooked-tick" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" pathLength="1" /></svg>
{/snippet}

{#if !cooked}
	<a class="btn btn-secondary cooked-btn" href="/auth/login?next={encodeURIComponent(next)}" title="Войдите, чтобы отмечать приготовленное">{@render tick()} Я приготовил</a>
{:else if done || confirmed}
	<span class="cooked-wrap">
		<!-- Not "disabled": the focus must stay on it after a press from the keyboard. -->
		<button type="button" class={['btn btn-secondary cooked-btn', done && 'on', party && 'party']} aria-disabled={done} onclick={press}>
			{@render tick()}
			{done ? 'Приготовлено!' : 'Я приготовил'}
		</button>
		{#if party}
			<span class="cooked-sparks" aria-hidden="true" onanimationend={() => (party = false)}>
				{#each { length: SPARKS }, i (i)}<i style:--turn="{(360 / SPARKS) * i}deg"></i>{/each}
			</span>
		{/if}
		{#if failed}<span class="cooked-failed" role="alert">Не получилось, попробуйте ещё раз</span>{/if}
	</span>
{/if}

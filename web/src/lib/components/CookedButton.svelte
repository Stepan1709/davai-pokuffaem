<script lang="ts">
	/**
	 * «Я приготовил»: at a press the button fills, its tick is drawn and small sparks fly out.
	 * Then it waits: the same dish counts once in twelve hours. CookedNote says until when.
	 * Pointed at again with a mouse, it offers to take the mark back; a finger or a key asks first
	 * by one press and takes it back by another.
	 */
	import { onDestroy } from 'svelte';
	import { invalidateAll } from '$app/navigation';
	import { tellCooked } from '#lib/cooked.js';
	import type { Cooked } from '#lib/types.js';

	let {
		slug,
		cooked,
		confirmed,
		next,
		ondone
	}: {
		slug: string;
		cooked?: Cooked;
		confirmed?: boolean;
		/** Where a guest returns after signing in. */
		next: string;
		/** Told once the server has the mark. */
		ondone?: () => void;
	} = $props();

	const SPARKS = 10;
	/** How long the question stays. */
	const ASK_FOR = 4000;
	/** What is on its way to the server: shown at once, put back if the server says no. */
	let sending = $state<'mark' | 'undo' | null>(null);
	let failed = $state(false);
	let party = $state(false);
	/** The mouse came to a button already marked: not right after the press, when it is still there. */
	let pointed = $state(false);
	let asking = $state(false);
	let forgetting: ReturnType<typeof setTimeout> | undefined;
	onDestroy(() => clearTimeout(forgetting));
	const done = $derived(sending ? sending === 'mark' : !!cooked?.recent);
	const undoing = $derived((pointed || asking) && done && !sending && !!cooked?.undo);

	async function press() {
		if (sending || (done && !cooked?.undo)) return;
		clearTimeout(forgetting);
		if (done && !undoing) {
			asking = true;
			forgetting = setTimeout(() => (asking = false), ASK_FOR);
			return;
		}
		const on = !done;
		sending = on ? 'mark' : 'undo';
		pointed = asking = false;
		failed = false;
		party = on;
		try {
			await tellCooked(slug, on);
			await invalidateAll();
			if (on) ondone?.();
		} catch {
			failed = true;
			party = false;
		} finally {
			sending = null;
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
		<button
			type="button"
			class={['btn btn-secondary cooked-btn', done && 'on', undoing && 'undoing', party && 'party']}
			aria-disabled={done && !cooked?.undo}
			onclick={press}
			onpointerenter={(event) => (pointed = done && event.pointerType === 'mouse')}
			onpointerleave={() => (pointed = false)}
		>
			{#if undoing}
				<svg class="cooked-tick" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M7 7l10 10M17 7L7 17" /></svg>
			{:else}
				{@render tick()}
			{/if}
			<!-- The longer words keep their place, so that the button does not shrink under the mouse. -->
			<span class="cooked-words">
				{#if undoing}<span class="cooked-keep" aria-hidden="true">Приготовлено!</span>{/if}
				<span>{undoing ? (asking ? 'Отменить?' : 'Отменить') : done ? 'Приготовлено!' : 'Я приготовил'}</span>
			</span>
		</button>
		{#if party}
			<span class="cooked-sparks" aria-hidden="true" onanimationend={() => (party = false)}>
				{#each { length: SPARKS }, i (i)}<i style:--turn="{(360 / SPARKS) * i}deg"></i>{/each}
			</span>
		{/if}
		{#if failed}<span class="cooked-failed" role="alert">Не получилось, попробуйте ещё раз</span>{/if}
	</span>
{/if}

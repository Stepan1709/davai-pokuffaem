<script lang="ts">
	/** Under «Я приготовил»: how many times, when it can be told again, and a way to take it back. */
	import { invalidateAll } from '$app/navigation';
	import { tellCooked } from '#lib/cooked.js';
	import { soon, times } from '#lib/format.js';
	import type { Cooked } from '#lib/types.js';

	let { slug, cooked }: { slug: string; cooked?: Cooked } = $props();
	let busy = $state(false);
	let failed = $state(false);

	async function undo() {
		if (busy) return;
		busy = true;
		failed = false;
		try {
			await tellCooked(slug, false);
			await invalidateAll();
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

<div class="muted cooked-note" role="status">
	{#if cooked?.times}
		{#key cooked.times}<span class="cooked-count">Вы готовили это блюдо {times(cooked.times)}.</span>{/key}
		{#if cooked.recent && cooked.until}Снова можно отметить {soon(cooked.until)}.{/if}
		{#if cooked.undo}<button type="button" class="link-btn" onclick={undo} disabled={busy}>Отменить</button>{/if}
		{#if failed}Не получилось отменить, попробуйте ещё раз.{/if}
	{/if}
</div>

<script lang="ts">
	import { onDestroy } from 'svelte';
	import { goto } from '$app/navigation';
	import CookedButton from '#lib/components/CookedButton.svelte';
	import CookedNote from '#lib/components/CookedNote.svelte';
	import CookMode from '#lib/components/CookMode.svelte';
	import Verdict from '#lib/components/Verdict.svelte';

	/** Long enough to see the button fill. */
	const LEAVE_AFTER = 1500;

	let { data } = $props();
	const back = $derived(`/recipe/${data.slug}/?servings=${data.recipe.servings}`);
	let leaving: ReturnType<typeof setTimeout> | undefined;
	onDestroy(() => clearTimeout(leaving));
</script>

<svelte:head>
	<title>Готовим: {data.recipe.title}</title>
	<meta name="robots" content="noindex" />
</svelte:head>

{#if data.verdict}<div class="container" style="padding-top: 1rem"><Verdict verdict={data.verdict} /></div>{/if}
<CookMode recipe={data.recipe} storageKey="cook:{data.slug}:{data.recipe.recipe_id}" {back}>
	{#snippet finish(busy, forget)}
		<CookedButton
			slug={data.slug}
			cooked={data.cooked}
			confirmed={data.confirmed}
			next="/cook/{data.slug}?servings={data.recipe.servings}"
			ondone={() => {
				clearTimeout(leaving);
				leaving = setTimeout(() => {
					// A timer still going would not be heard from another page; the mark may be taken back.
					if (busy || !data.cooked?.recent) return;
					forget();
					void goto(back);
				}, LEAVE_AFTER);
			}}
		/>
		<CookedNote slug={data.slug} cooked={data.cooked} />
		{#if data.cooked?.recent}
			{#if busy}<p class="muted">Таймер ещё идёт: дождитесь сигнала здесь.</p>{/if}
			<p><a class="btn" href={back} onclick={() => { if (!busy) forget(); }}>Вернуться к рецепту</a></p>
		{/if}
	{/snippet}
</CookMode>

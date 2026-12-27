<script lang="ts">
	import CookedButton from '#lib/components/CookedButton.svelte';
	import CookedNote from '#lib/components/CookedNote.svelte';
	import CookMode from '#lib/components/CookMode.svelte';
	import Verdict from '#lib/components/Verdict.svelte';

	let { data } = $props();
</script>

<svelte:head>
	<title>Готовим: {data.recipe.title}</title>
	<meta name="robots" content="noindex" />
</svelte:head>

{#if data.verdict}<div class="container" style="padding-top: 1rem"><Verdict verdict={data.verdict} /></div>{/if}
<CookMode
	recipe={data.recipe}
	storageKey="cook:{data.slug}:{data.recipe.recipe_id}"
	back="/recipe/{data.slug}/?servings={data.recipe.servings}"
>
	{#snippet finish()}
		<CookedButton slug={data.slug} cooked={data.cooked} confirmed={data.confirmed} next="/cook/{data.slug}?servings={data.recipe.servings}" />
		<CookedNote slug={data.slug} cooked={data.cooked} />
		{#if data.cooked?.recent}<p><a href="/recipe/{data.slug}/?tab=cooked&photo=1">Показать, что получилось</a></p>{/if}
	{/snippet}
</CookMode>

<script lang="ts">
	import CookedButton from '#lib/components/CookedButton.svelte';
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
		<CookedButton page="/recipe/{data.slug}" cooked={data.cooked} confirmed={data.confirmed} next="/cook/{data.slug}?servings={data.recipe.servings}" />
	{/snippet}
</CookMode>

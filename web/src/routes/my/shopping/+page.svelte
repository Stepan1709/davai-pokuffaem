<script lang="ts">
	import ShoppingList from '#lib/components/ShoppingList.svelte';

	let { data, form } = $props();
</script>

<svelte:head><title>Список покупок — Давай покуфаем</title></svelte:head>

<main class="container stack shopping-page">
	<div class="page-head"><h1>Список покупок</h1></div>
	<ShoppingList list={data.shopping} mark="/my/shopping/mark" confirmed={data.confirmed} error={form?.error ? String(form.error) : ''}>
		{#snippet nothing()}
			<p class="muted">Пока пусто. Откройте рецепт в <a href="/catalog">каталоге</a> и нажмите «В список покупок» под ингредиентами.</p>
		{/snippet}
	</ShoppingList>
</main>

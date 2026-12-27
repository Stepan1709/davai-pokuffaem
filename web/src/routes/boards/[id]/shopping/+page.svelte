<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import ShoppingList from '#lib/components/ShoppingList.svelte';
	import { dishes } from '#lib/format.js';

	let { data, form } = $props();
	const list = $derived(data.shopping);
	const started = $derived(list.recipes.length > 0);

	// Others buy at the same time: what they ticked shows up without reloading the page.
	const EVERY = 15_000;
	onMount(() => {
		const look = () => {
			if (document.visibilityState === 'visible') void invalidateAll();
		};
		const timer = setInterval(look, EVERY);
		document.addEventListener('visibilitychange', look);
		return () => {
			clearInterval(timer);
			document.removeEventListener('visibilitychange', look);
		};
	});
</script>

<svelte:head>
	<title>Покупки: {data.title} — Давай покуфаем</title>
	<meta name="robots" content="noindex" />
</svelte:head>

<main class="container stack shopping-page">
	<div class="page-head">
		<h1>Список покупок</h1>
		<p class="muted">Доска <a href="/boards/{data.id}">{data.title}</a>. Список один на всех: что отметили вы, видят остальные участники.</p>
	</div>
	{#if data.missing}
		<form class="card form collect" method="post" action="?/collect">
			<p>{started ? `На доске новое: ${dishes(data.missing)}. Добавить продукты в список?` : `Соберём продукты сразу на всё: ${dishes(data.missing)}.`}</p>
			<div class="row">
				<label class="field">
					<span class="label">Порций каждого блюда</span>
					<input name="servings" type="number" min="1" max="100" inputmode="numeric" placeholder="как в рецепте" />
				</label>
				<button class="btn" type="submit">{started ? 'Добавить' : 'Собрать список'}</button>
			</div>
		</form>
	{/if}
	<ShoppingList {list} mark="/boards/{data.id}/shopping/mark" confirmed error={form?.error ? String(form.error) : ''}>
		{#snippet nothing()}
			{#if started && !data.missing}
				<p class="muted">Всё куплено и убрано.</p>
				<form method="post" action="?/clear"><input type="hidden" name="what" value="all" /><button class="btn btn-secondary" type="submit">Начать заново</button></form>
			{:else}
				<p class="muted">{data.missing ? 'Список пока пуст.' : 'Список пуст: на доске ещё нет рецептов.'}</p>
			{/if}
		{/snippet}
	</ShoppingList>
</main>

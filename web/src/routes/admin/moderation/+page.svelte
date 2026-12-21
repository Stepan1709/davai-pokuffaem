<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
</script>

<svelte:head><title>Модерация — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back />
	<h1>Модерация</h1>
	{#if form?.error}<Notice>{form.error}</Notice>{/if}
	<p class="muted">Рецепты публикуются сразу после стоп-фильтра. Здесь то, что скрыто по жалобам читателей.</p>
	<h2>Скрыто по жалобам</h2>
	<ul class="list">
		{#each data.reported as item (item.recipe_id)}
			<li class="stack">
				<strong>{item.title || 'Без названия'}</strong> <span class="muted">· жалоб: {item.reasons.length}</span>
				<ul>{#each item.reasons as reason, i (i)}<li>{reason}</li>{/each}</ul>
				<div class="row">
					<form method="post" action="?/restore"><input type="hidden" name="id" value={item.recipe_id} /><button class="btn" type="submit">Вернуть рецепт</button></form>
					<form method="post" action="?/keep"><input type="hidden" name="id" value={item.recipe_id} /><button class="btn btn-secondary" type="submit">Оставить скрытым</button></form>
				</div>
			</li>
		{:else}
			<li class="muted">Жалоб нет.</li>
		{/each}
	</ul>
</main>

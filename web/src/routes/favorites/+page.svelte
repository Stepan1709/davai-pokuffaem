<script lang="ts">
	let { data } = $props();
</script>

<svelte:head><title>Избранное — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="page-head"><h1>Избранное</h1></div>
	<ul class="list">
		{#each data.items as item (item.slug)}
			<li class="row" style="justify-content: space-between; align-items: center">
				<span>
					{#if item.hidden}{item.title} <em class="muted">(рецепт скрыт)</em>{:else}<a href="/recipe/{item.slug}/">{item.title}</a>{/if}
				</span>
				<form method="post" action="?/remove">
					<input type="hidden" name="slug" value={item.slug} />
					<input type="hidden" name="back" value="list" />
					<button class="btn btn-secondary" type="submit">Убрать</button>
				</form>
			</li>
		{:else}
			<li class="muted">Пока пусто. Добавляйте рецепты кнопкой «В избранное» на их страницах.</li>
		{/each}
	</ul>
</main>

<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import { when } from '#lib/format.js';

	let { data, form } = $props();
</script>

<svelte:head><title>Очередь модерации — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back />
	<h1>Очередь модерации</h1>
	{#if form?.error}<Notice>{form.error}</Notice>{/if}
	<ul class="list">
		{#each data.rows as row (row.revision_id)}
			<li class="row" style="justify-content: space-between; align-items: center">
				<span>
					<a href="/admin/moderation/{row.revision_id}"><strong>{row.title || 'Без названия'}</strong></a>
					<span class="chip">{row.changes_published ? 'правка опубликованного' : 'новый'}</span>
					{#if row.ai_verdict}<span class="muted">· {data.verdicts[row.ai_verdict]}</span>{/if}
					{#if row.submitted_at}<span class="muted">· {when(row.submitted_at)}</span>{/if}
				</span>
				<a class="btn btn-secondary" href="/admin/moderation/{row.revision_id}">Проверить</a>
			</li>
		{:else}
			<li class="muted">Очередь пуста.</li>
		{/each}
	</ul>

	<h2 style="margin-top: 2rem">Жалобы</h2>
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

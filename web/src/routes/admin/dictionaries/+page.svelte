<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	const error = $derived(form?.error ?? data.error);
</script>

<svelte:head><title>Кухни и типы блюд — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back />
	<div class="stack" style="max-width: 44rem">
		<h1>Кухни и типы блюд</h1>
		{#if error}<Notice>{error}</Notice>{/if}
		<p class="muted">Новые пункты сразу появляются в форме рецепта. Удалять пункты нельзя: на них могут ссылаться рецепты.</p>
		{#each Object.entries(data.lists) as [kind, rows] (kind)}
			<div class="card stack">
				<h2>{data.titles[kind]}</h2>
				{#each rows as row (row.id)}
					<form class="row" method="post" action="?/rename" style="align-items: end">
						<input type="hidden" name="kind" value={kind} /><input type="hidden" name="id" value={row.id} />
						<div class="field" style="flex: 1; min-width: 12rem"><label for="{kind}-{row.id}">{row.code}</label><input id="{kind}-{row.id}" name="name" value={row.name} /></div>
						<button class="btn btn-secondary" type="submit">Переименовать</button>
					</form>
				{/each}
				<form class="row" method="post" action="?/add" style="align-items: end">
					<input type="hidden" name="kind" value={kind} />
					<div class="field" style="flex: 1; min-width: 12rem"><label for="new-{kind}">Добавить</label><input id="new-{kind}" name="name" /></div>
					<button class="btn" type="submit">Добавить</button>
				</form>
			</div>
		{/each}
	</div>
</main>

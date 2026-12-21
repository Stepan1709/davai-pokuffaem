<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import RecipeArticle from '#lib/components/RecipeArticle.svelte';

	let { data, form } = $props();
	const error = $derived(form?.error ?? data.error);
</script>

<svelte:head><title>Проверка рецепта — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back href="/admin/moderation" label="Очередь" />
	<h1>Проверка рецепта</h1>
	{#if data.verdict}<p><span class="chip">{data.verdict}</span></p>{/if}
	{#if error}<Notice>{error}</Notice>{/if}
	{#if data.typos.length}
		<p>Возможные опечатки: {#each data.typos as typo, i (i)}<mark>{typo.word}</mark> → {typo.suggestion}{i < data.typos.length - 1 ? ', ' : ''}{/each}</p>
	{/if}
	<div class="row" style="align-items: start; margin-bottom: 1.5rem">
		<form method="post" action="?/publish"><button class="btn" type="submit">Опубликовать</button></form>
		<form class="card form" method="post" action="?/return" style="flex: 1; min-width: 18rem">
			<Field label="Причина возврата (автор её увидит)" name="reason" as="textarea" rows={3} maxlength={500} />
			<div><button class="btn btn-secondary" type="submit">Вернуть автору</button></div>
		</form>
	</div>
	<RecipeArticle recipe={data.recipe} servings={false} />
</main>

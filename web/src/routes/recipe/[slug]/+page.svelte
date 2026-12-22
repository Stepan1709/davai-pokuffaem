<script lang="ts">
	import Avatar from '#lib/components/Avatar.svelte';
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import Verdict from '#lib/components/Verdict.svelte';
	import RecipeArticle from '#lib/components/RecipeArticle.svelte';

	let { data, form } = $props();
	const r = $derived(data.recipe);
	const signedIn = $derived(!!data.session.user);
</script>

<svelte:head>
	<title>{r.title} — Давай покуфаем</title>
	{#if !r.complete}<meta name="robots" content="noindex" />{/if}
	{@html '<script type="application/ld+json">' + r.markup + '</script>'}
</svelte:head>

<main class="container">
	{#if data.verdict}<Verdict verdict={data.verdict} />{/if}

	<RecipeArticle recipe={r}>
		{#snippet actions()}
			{#if data.author}
				<a class="author" href="/u/{data.author.handle}">
					<Avatar face={data.author} size={32} />
					<span>{data.author.name}</span>
				</a>
			{/if}
				<div class="row" style="margin-top: 1rem">
					<a class="btn" href="/cook/{data.slug}?servings={r.servings}">Готовить по шагам</a>
					{#if !signedIn}
						<a class="btn btn-secondary" href="/auth/login?next=/recipe/{data.slug}/">Войдите, чтобы добавить в избранное</a>
					{:else if data.kept}
						<form method="post" action="?/drop"><input type="hidden" name="back" value="recipe" /><button class="btn btn-secondary" type="submit">Убрать из избранного</button></form>
					{:else if data.confirmed}
						<form method="post" action="?/keep"><button class="btn btn-secondary" type="submit">В избранное</button></form>
					{:else}
						<span class="muted">Подтвердите почту, чтобы добавлять рецепты в избранное.</span>
					{/if}
				</div>
			{#if form?.error}<Notice>{form.error}</Notice>{/if}
		{/snippet}
	</RecipeArticle>

	{#if data.can_report}
		<form class="card form" method="post" action="?/report">
			<h2>Пожаловаться на рецепт</h2>
			<Field label="Причина" name="reason" as="select" value="" options={[['', 'выберите причину'], ...Object.entries(data.report_reasons ?? {})]} />
			<Field label="Подробнее, если нужно (до 200 символов)" name="comment" as="textarea" rows={2} maxlength={200} />
			<div><button class="btn btn-secondary" type="submit">Пожаловаться</button></div>
		</form>
	{/if}
</main>

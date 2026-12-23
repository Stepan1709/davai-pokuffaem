<script lang="ts">
	/** What a person cooks: on their profile, told by «Я приготовил» and by posts with recipes. */
	import { num, perDay, times } from '#lib/format.js';
	import type { Cooking } from '#lib/types.js';

	let { cooking, own }: { cooking: Cooking; own: boolean } = $props();
</script>

<section class="card cooking" aria-labelledby="cooking-title">
	<h2 id="cooking-title">На кухне</h2>
	{#if cooking.dishes}
		<dl>
			<div><dt>Приготовлено блюд</dt><dd>{num(cooking.dishes)}</dd></div>
			<div><dt>Разных рецептов</dt><dd>{num(cooking.different)}</dd></div>
			<div title="За последние 30 дней"><dt>В среднем в день</dt><dd>{perDay(cooking.per_day)}</dd></div>
			{#if cooking.cuisine}<div><dt>Любимая кухня</dt><dd class="words">{cooking.cuisine}</dd></div>{/if}
			{#if cooking.favourite}
				<div><dt>Любимое блюдо</dt><dd class="words"><a href="/recipe/{cooking.favourite.slug}/">{cooking.favourite.title}</a> <small class="muted">{times(cooking.favourite.times)}</small></dd></div>
			{/if}
		</dl>
	{:else if own}
		<p class="muted">Нажимайте «Я приготовил» на странице рецепта, и здесь появится ваша статистика.</p>
	{/if}
</section>

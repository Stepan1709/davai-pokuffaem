<script lang="ts">
	/** What a person cooks and for how many weeks in a row: told by «Я приготовил» and by posts with recipes. */
	import { dayName, inWeeks, num, perDay, times } from '#lib/format.js';
	import type { Cooking, CookingStreak } from '#lib/types.js';
	import FlameMark from './FlameMark.svelte';

	let {
		cooking,
		streak,
		own
	}: {
		/** Nothing for those to whom the profile is closed; the flame is for everyone. */
		cooking: Cooking | null;
		streak: CookingStreak | null;
		own: boolean;
	} = $props();
</script>

{#snippet freeze(week: string, label: string)}
	<form method="post" action="?/freeze"><input type="hidden" name="week" value={week} /><button class="btn btn-secondary" type="submit">{label}</button></form>
{/snippet}

<section class="card cooking" aria-labelledby="cooking-title">
	<h2 id="cooking-title">На кухне</h2>
	{#if streak}
		<div class="own-streak">
			<FlameMark length={streak.length} size={56} />
			<div>
				<p><strong>{streak.length ? `${inWeeks(streak.length)} подряд с готовкой` : 'Серия погасла'}</strong>{#if streak.best > streak.length}<span class="muted">, рекорд {inWeeks(streak.best)}</span>{/if}</p>
				{#if own}
					<p class="muted">
						{#if streak.done}На этой неделе блюдо уже есть.{:else if streak.frozen === 'this'}Эта неделя заморожена, серия не погаснет.{:else if streak.length}Приготовьте что-нибудь до воскресенья, чтобы продолжить.{:else}Приготовьте что-нибудь на этой неделе, и она начнётся заново.{/if}
						{#if streak.frozen === 'next'}Следующая неделя заморожена.{/if}
					</p>
					{#if streak.length}
						<div class="row">
							{#if streak.frozen}
								{@render freeze('off', 'Отменить заморозку')}
							{:else}
								{#if streak.can_freeze}{@render freeze('this', 'Заморозить эту неделю')}{/if}
								{#if streak.can_freeze_next}{@render freeze('next', 'Заморозить следующую')}{:else if streak.freeze_from}<span class="muted">Заморозить снова можно с {dayName(streak.freeze_from)}.</span>{/if}
							{/if}
						</div>
					{/if}
				{/if}
			</div>
		</div>
	{/if}
	{#if cooking?.dishes}
		<dl>
			<div><dt>Приготовлено блюд</dt><dd>{num(cooking.dishes)}</dd></div>
			<div><dt>Разных рецептов</dt><dd>{num(cooking.different)}</dd></div>
			<div title="За последние 30 дней"><dt>В среднем в день</dt><dd>{perDay(cooking.per_day)}</dd></div>
			{#if cooking.cuisine}<div><dt>Любимая кухня</dt><dd class="words">{cooking.cuisine}</dd></div>{/if}
			{#if cooking.favourite}
				<div><dt>Любимое блюдо</dt><dd class="words"><a href="/recipe/{cooking.favourite.slug}/">{cooking.favourite.title}</a> <small class="muted">{times(cooking.favourite.times)}</small></dd></div>
			{/if}
		</dl>
	{:else if own && !streak}
		<p class="muted">Нажимайте «Я приготовил» на странице рецепта, и здесь появятся ваша статистика и серия недель с готовкой.</p>
	{/if}
</section>

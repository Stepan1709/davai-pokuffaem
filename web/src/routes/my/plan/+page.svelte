<script lang="ts">
	import { onMount } from 'svelte';
	import { invalidateAll } from '$app/navigation';
	import MatchChip from '#lib/components/MatchChip.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import RecipePicker from '#lib/components/RecipePicker.svelte';
	import { tellCooked } from '#lib/cooked.js';
	import { dishes, lasting } from '#lib/format.js';
	import { dayFacts, dayTitle, done, openDays, shift, weekTitle } from '#lib/plan.js';
	import { putOnDay } from '#lib/planned.js';
	import type { FoundRecipe } from '#lib/server/posts.js';

	let { data, form } = $props();
	const here = $derived(`&week=${data.monday}`);
	const open = $derived(openDays(data.today, data.this_week));
	const said = $derived(done(form));
	const ahead = $derived(data.days.some((day) => !day.past));
	let live = $state(false);
	let problem = $state('');
	let busy = $state(false);
	/** The day a recipe is being chosen for. */
	let day = $state('');
	let picking = $state(false);
	onMount(() => (live = true));

	async function add(recipe: FoundRecipe) {
		problem = await putOnDay(recipe.slug, day);
		await invalidateAll();
	}

	async function cooked(slug: string) {
		if (busy) return;
		busy = true;
		problem = '';
		try {
			await tellCooked(slug, true);
			await invalidateAll();
		} catch {
			problem = 'Не получилось отметить. Одно блюдо можно отмечать раз в 12 часов.';
		} finally {
			busy = false;
		}
	}
</script>

{#snippet press(action: string, label: string, main = false)}
	<form method="post" action="?/{action}{here}"><input type="hidden" name="week" value={data.monday} /><button class="btn {main ? '' : 'btn-secondary'}" type="submit">{label}</button></form>
{/snippet}

<svelte:head><title>Мой план на неделю — Давай покуфаем</title></svelte:head>

<main class="container stack plan-page">
	<div class="page-head"><h1>Мой план на неделю</h1></div>
	<nav class="plan-weeks" aria-label="Недели">
		{#if data.monday > data.first_week}<a class="btn btn-secondary" href="?week={shift(data.monday, -7)}" aria-label="Неделя раньше">←</a>{:else}<span></span>{/if}
		<p><strong>{weekTitle(data.monday)}</strong><br /><small class="muted">{data.monday === data.this_week ? 'эта неделя' : data.monday > data.this_week ? 'следующая неделя' : 'прошедшая неделя'}</small></p>
		{#if data.monday < data.last_week}<a class="btn btn-secondary" href="?week={shift(data.monday, 7)}" aria-label="Неделя позже">→</a>{:else}<span></span>{/if}
	</nav>

	{#if form?.error}<Notice>{form.error}</Notice>{/if}
	{#if problem}<Notice>{problem}</Notice>{/if}
	{#if said}<Notice kind="ok">{said}</Notice>{/if}
	{#if form && 'collected' in form}<Notice kind="ok">Продукты в <a href="/my/shopping">списке покупок</a>.</Notice>{/if}

	{#if ahead}
		<div class="row">
			{#if data.to_buy}{@render press('collect', `Собрать покупки: ${dishes(data.to_buy)}`, true)}{/if}
			{#if data.can_fill}{@render press('fill', 'Заполнить пустые дни')}{/if}
			{#if data.can_copy}{@render press('copy', 'Повторить прошлую неделю')}{/if}
		</div>
		{#if data.can_fill}<p class="muted">На пустые дни поставим по блюду, которое вам подходит. Любое можно заменить.</p>{/if}
	{/if}

	{#each data.days as one (one.day)}
		<section class={['card', 'plan-day', { past: one.past }]} aria-labelledby="day-{one.day}">
			<h2 id="day-{one.day}">{dayTitle(one.day)}{#if one.day === data.today}{' '}<span class="chip">сегодня</span>{/if}</h2>
			{#if one.dishes.length}
				<ul>
					{#each one.dishes as dish (dish.id)}
						<li>
							{#if dish.card}
								<a class="plan-dish" href="/recipe/{dish.card.slug}/">{dish.card.title}</a>
								<div class="meta">
									<MatchChip percent={dish.card.match} />
									{#if dish.card.minutes}<span>⏱ {lasting(dish.card.minutes)}</span>{/if}
									<span>порций: {dish.servings}</span>
									{#if dish.cooked}<span class="chip">приготовлено</span>{:else if dish.listed}<span class="chip">в покупках</span>{/if}
								</div>
								{#if dish.card.problems.length}<p class="field-error ym-hide-content">Вам не подходит: {dish.card.problems.join('; ')}</p>{/if}
							{:else}
								<p class="muted">Этот рецепт больше недоступен.</p>
							{/if}
							<div class="row plan-acts">
								{#if dish.card && !dish.cooked && one.day === data.today}
									<a class="btn btn-secondary" href="/cook/{dish.card.slug}?servings={dish.servings}">Готовить</a>
									{#if live}<button class="btn btn-secondary" type="button" disabled={busy} onclick={() => dish.card && cooked(dish.card.slug)}>Я приготовил</button>{/if}
								{/if}
								{#if !one.past}
									<details class="plan-edit">
										<summary>Изменить</summary>
										<form class="row" method="post" action="?/edit{here}">
											<input type="hidden" name="id" value={dish.id} />
											<label>День <select name="day">{#each open as day (day)}<option value={day} selected={day === one.day}>{dayTitle(day)}</option>{/each}</select></label>
											<label>Порций <input type="number" name="servings" min="1" max="100" required value={dish.servings} /></label>
											<button class="btn" type="submit">Сохранить</button>
										</form>
									</details>
								{/if}
								<form method="post" action="?/remove{here}"><input type="hidden" name="id" value={dish.id} /><button class="link-btn muted" type="submit" aria-label="Убрать из плана: {dish.card?.title ?? 'недоступный рецепт'}">Убрать</button></form>
							</div>
						</li>
					{/each}
				</ul>
				{#if dayFacts(one, data.goals).length}<p class="muted ym-hide-content plan-facts">По порции каждого блюда: {dayFacts(one, data.goals).join(', ')}</p>{/if}
			{:else}
				<p class="muted">{one.past ? 'Ничего не было запланировано.' : 'Пока пусто.'}</p>
			{/if}
			{#if live && !one.past}<button class="btn btn-secondary" type="button" aria-label="Добавить блюдо на {dayTitle(one.day)}" onclick={() => { day = one.day; picking = true; }}>Добавить блюдо</button>{/if}
		</section>
	{/each}
	<p class="muted">План видите только вы.</p>
	<RecipePicker bind:open={picking} chosen={add} taken={data.days.find((one) => one.day === day)?.dishes.flatMap((dish) => dish.card?.slug ?? []) ?? []} title="Добавить блюдо" there="уже в этом дне" />
</main>

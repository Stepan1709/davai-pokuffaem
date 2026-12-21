<script lang="ts">
	import Field from '#lib/components/Field.svelte';
	import { num } from '#lib/format.js';

	let { data } = $props();
	const q = $derived(data.query);
	const choices = (map: Record<string, string>, any: string): [string, string][] => [['', any], ...Object.entries(map)];
	const range = (key: string) => q.ranges[key] ?? '';
</script>

<svelte:head><title>Каталог рецептов — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="page-head"><h1>Каталог</h1></div>

	<form class="card form" method="get" action="/catalog">
		<Field label="Поиск по названию, продуктам и тегам" name="q" value={q.q} maxlength={200} />
		<div class="filters">
			<Field label="Кухня" name="cuisine" as="select" value={q.cuisine} options={choices(data.cuisines, 'любая')} />
			<Field label="Тип блюда" name="dish_type" as="select" value={q.dish_type} options={choices(data.dish_types, 'любой')} />
			<Field label="Сложность" name="difficulty" as="select" value={q.difficulty} options={choices(data.difficulties, 'любая')} />
			<Field label="Тип питания" name="diet" as="select" value={q.diet} options={choices(data.diets, 'любой')} />
			<Field label="Есть вариант" name="without" as="select" value={q.without} options={choices(data.kinds, 'любой')} />
			<Field label="Готовить не дольше, минут" name="max_minutes" inputmode="numeric" value={q.max_minutes ?? ''} />
		</div>
		<details>
			<summary class="label">КБЖУ на порцию</summary>
			<div class="filters" style="margin-top: 0.8rem">
				{#each [['kcal', 'Калории'], ['protein', 'Белки'], ['fat', 'Жиры'], ['carbs', 'Углеводы']] as [key, label] (key)}
					<Field label="{label}: от" name="{key}_min" inputmode="numeric" value={range(key + '_min')} />
					<Field label="{label}: до" name="{key}_max" inputmode="numeric" value={range(key + '_max')} />
				{/each}
			</div>
		</details>
		<div class="filters">
			<Field label="Без этих продуктов (по одному в строке)" name="exclude" as="textarea" rows={2} value={q.exclude} />
			<Field label="Что приготовить из того, что есть (по одному в строке)" name="have" as="textarea" rows={3} value={q.have} />
		</div>
		{#if data.found.unknown_have.length}<p class="field-error">Не нашли в справочнике: {data.found.unknown_have.join(', ')}.</p>{/if}
		<div class="row" style="align-items: end">
			<div style="min-width: 14rem"><Field label="Порядок" name="sort" as="select" value={q.sort}
				options={[['', 'по умолчанию'], ['new', 'новое'], ['fast', 'быстрее приготовить'], ['relevance', 'по совпадению']]} /></div>
			<button class="btn" type="submit">Найти</button>
			<a class="btn btn-secondary" href="/catalog">Сбросить</a>
		</div>
	</form>

	{#if data.found.personal}
		<p style="margin-top: 1rem">Рецепты, которые вам не подходят по анкете, скрыты. <a href={data.show_all_link}>Показать всё</a></p>
	{/if}

	<div class="grid" style="margin-top: 1.5rem">
		{#each data.found.cards as card (card.slug)}
			<a class="dish" href="/recipe/{card.slug}/">
				<h3>{card.title}</h3>
				<div class="meta">
					{#if card.minutes}<span>⏱ {card.minutes} мин</span>{/if}
					{#if card.cuisine}<span>{card.cuisine}</span>{/if}
					<span>{num(Math.round(card.kcal))} ккал на порцию</span>
					{#if card.have}<span>есть {card.have}</span>{/if}
				</div>
				{#if card.problems.length}<span class="field-error">Вам не подходит: {card.problems.join('; ')}</span>{/if}
			</a>
		{:else}
			<p class="muted">Ничего не нашлось.</p>
		{/each}
	</div>
	{#if data.next_url}<p style="margin-top: 1.5rem"><a class="btn btn-secondary" href={data.next_url}>Показать ещё</a></p>{/if}
</main>

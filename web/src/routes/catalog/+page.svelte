<script lang="ts">
	import Field from '#lib/components/Field.svelte';
	import ProductPicker from '#lib/components/ProductPicker.svelte';
	import { add, parse, remove, type Lists, type Which } from '#lib/products.js';
	import { num } from '#lib/format.js';

	let { data } = $props();
	const q = $derived(data.query);
	const choices = (map: Record<string, string>, any: string): [string, string][] => [['', any], ...Object.entries(map)];
	const range = (key: string) => q.ranges[key] ?? '';

	// The lists start from the address of the page and live in the browser until the form is sent.
	let lists = $state<Lists>({ have: [], exclude: [] });
	let warning = $state('');
	$effect.pre(() => {
		lists = { have: parse(q.have), exclude: parse(q.exclude) };
		warning = '';
	});
	function pick(which: Which, product: string) {
		const result = add(lists, which, product);
		lists = result.lists;
		warning = result.warning;
	}
	function drop(which: Which, product: string) {
		lists = remove(lists, which, product);
		warning = '';
	}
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
		<div class="filters pickers">
			<ProductPicker label="Что приготовить из того, что есть" name="have" items={lists.have}
				onpick={(product) => pick('have', product)} onremove={(product) => drop('have', product)} />
			<ProductPicker label="Без этих продуктов" name="exclude" items={lists.exclude}
				onpick={(product) => pick('exclude', product)} onremove={(product) => drop('exclude', product)} />
		</div>
		{#if warning}<p class="notice-warn" role="status">{warning}</p>{/if}
		{#if data.found.conflicts?.length}<p class="notice-warn">Указаны и в «Что есть», и в «Без этих продуктов»: {data.found.conflicts.join(', ')}. Ищем без них.</p>{/if}
		{#if data.found.unknown_have.length}<p class="field-error">Не нашли в справочнике: {data.found.unknown_have.join(', ')}.</p>{/if}
		<div class="row" style="align-items: end">
			<div style="min-width: 14rem"><Field label="Порядок" name="sort" as="select" value={q.sort}
				options={[['', 'по умолчанию'], ['new', 'новое'], ['fast', 'быстрее приготовить'], ['relevance', 'по совпадению']]} /></div>
			<button class="btn" type="submit">Найти</button>
			<a class="btn btn-secondary" href="/catalog">Сбросить</a>
		</div>
	</form>

	{#if data.found.personal}
		<p style="margin-top: 1rem">
			Рецепты, которые вам не подходят по анкете, скрыты. <a href={data.show_all_link}>Показать всё</a>
			{#if data.query.have}<br /><span class="muted">Продукты из «Что приготовить из того, что есть» анкета не запрещает: вдруг вы готовите не для себя.</span>{/if}
		</p>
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
				{#if card.swaps.length}<span class="swap-note">С заменой: {card.swaps.join('; ')}</span>{/if}
				{#if card.problems.length}<span class="field-error">Вам не подходит: {card.problems.join('; ')}</span>{/if}
			</a>
		{:else}
			<p class="muted">Ничего не нашлось.</p>
		{/each}
	</div>
	{#if data.next_url}<p style="margin-top: 1.5rem"><a class="btn btn-secondary" href={data.next_url}>Показать ещё</a></p>{/if}
</main>

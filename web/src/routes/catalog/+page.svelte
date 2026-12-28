<script lang="ts">
	import { onMount, tick, untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import { navigating, page } from '$app/state';
	import Check from '#lib/components/Check.svelte';
	import Field from '#lib/components/Field.svelte';
	import MatchChip from '#lib/components/MatchChip.svelte';
	import ProductPicker from '#lib/components/ProductPicker.svelte';
	import { add, parse, remove, type Lists, type Which } from '#lib/products.js';
	import { lasting, num } from '#lib/format.js';
	import { missing } from '#lib/match.js';
	import { FOLD_COOKIE, active, address, joined, moreAddress } from '#lib/catalog.js';
	import type { Card } from '#lib/types.js';

	let { data } = $props();

	// «Показать ещё» adds the next cards under those shown. They belong to one search: another
	// search starts from its first cards again. A way back to the page brings them back.
	let more = $state<{ search: string; cards: Card[]; next: string } | null>(null);
	const mine = $derived(more !== null && more.search === page.url.search ? more : null);
	const cards = $derived(mine ? joined(data.found.cards, mine.cards) : data.found.cards);
	const nextUrl = $derived(mine ? mine.next : data.next_url);
	let adding = $state(false);
	async function showMore(event: MouseEvent) {
		event.preventDefault();
		if (adding) return;
		adding = true;
		const search = page.url.search;
		try {
			const reply = await fetch(moreAddress(nextUrl));
			if (!reply.ok) throw new Error(String(reply.status));
			const next: { cards: Card[]; next_url: string } = await reply.json();
			if (search === page.url.search) {
				more = { search, cards: [...(mine?.cards ?? []), ...next.cards], next: next.next_url };
			}
		} catch {
			// The link still leads to the next page the old way.
			location.assign(nextUrl);
		} finally {
			adding = false;
		}
	}
	export const snapshot = {
		capture: () => $state.snapshot(more),
		restore: (value: typeof more) => (more = value)
	};
	const q = $derived(data.query);
	const choices = (map: Record<string, string>, any: string): [string, string][] => [['', any], ...Object.entries(map)];
	const range = (key: string) => q.ranges[key] ?? '';

	// The lists start from the address of the page; a search started here keeps them as they are.
	let lists = $state<Lists>({ have: [], exclude: [] });
	let warning = $state('');
	$effect.pre(() => {
		const fresh = { have: parse(q.have), exclude: parse(q.exclude) };
		// Only the address is followed here: the lists change in this page as well.
		untrack(() => {
			if (fresh.have.join() !== lists.have.join() || fresh.exclude.join() !== lists.exclude.join()) {
				lists = fresh;
				warning = '';
			}
		});
	});
	async function pick(which: Which, product: string) {
		const result = add(lists, which, product);
		lists = result.lists;
		warning = result.warning;
		await tick();
		search(0);
	}
	async function drop(which: Which, product: string) {
		lists = remove(lists, which, product);
		warning = '';
		await tick();
		search(0);
	}

	// With scripts the results follow the filters at once; without them the button sends the form.
	// A page that remembers its folding was seen with scripts: it starts as it will be once alive,
	// so that nothing jumps when the scripts start.
	const remembered = () => data.fold;
	let live = $state(remembered() !== null);
	let form: HTMLFormElement | undefined = $state();
	let timer: ReturnType<typeof setTimeout> | undefined;
	function search(delay: number) {
		clearTimeout(timer);
		timer = setTimeout(() => {
			if (!form) return;
			const target = address(new FormData(form));
			if (target !== page.url.pathname + page.url.search) {
				goto(target, { replace: true, reset: false });
			}
		}, delay);
	}
	// Typing waits for a pause; a choice in a list searches at once. The product pickers
	// search when a product is added or removed, not while its name is typed.
	function typed(event: Event) {
		const field = event.target as HTMLInputElement;
		if (field.name && field.type !== 'hidden') search(400);
	}
	function chose(event: Event) {
		const field = event.target as HTMLInputElement;
		if (field.tagName === 'SELECT' || field.type === 'checkbox') search(0);
	}

	// The filters fold away to leave room for the results; the choice is remembered.
	let open = $state(remembered() !== 'closed');
	const count = $derived(active(q));
	function remember() {
		document.cookie = `${FOLD_COOKIE}=${open ? 'open' : 'closed'}; path=/catalog; max-age=31536000; samesite=lax`;
	}
	onMount(() => {
		live = true;
		if (remembered() === null) {
			// Before the cookie the choice was kept in the browser; carried over once.
			open = localStorage.getItem('catalog-filters') !== 'closed';
			remember();
		}
	});
	function fold() {
		open = !open;
		remember();
	}
	const busy = $derived(navigating.to?.url.pathname === '/catalog');
</script>

<svelte:head><title>Каталог рецептов — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="page-head section-head"><h1>Каталог</h1></div>

	<form class="card form catalog-form" method="get" action="/catalog" bind:this={form} oninput={typed} onchange={chose}
		onsubmit={(event) => { event.preventDefault(); search(0); }}>
		<div class="catalog-search">
			<Field label="Поиск по названию, продуктам и тегам" name="q" value={q.q} maxlength={200} seen />
			{#if live}
				<button class="btn btn-secondary filters-toggle" type="button" aria-expanded={open} aria-controls="catalog-filters" onclick={fold}>
					{open ? 'Свернуть фильтры' : count ? `Фильтры · ${count}` : 'Фильтры'}
				</button>
			{/if}
		</div>
		<div id="catalog-filters" class="stack" hidden={!open}>
		<div class="filters">
			<Field label="Кухня" name="cuisine" as="select" value={q.cuisine} options={choices(data.cuisines, 'любая')} />
			<Field label="Тип блюда" name="dish_type" as="select" value={q.dish_type} options={choices(data.dish_types, 'любой')} />
			<Field label="Сложность" name="difficulty" as="select" value={q.difficulty} options={choices(data.difficulties, 'любая')} />
			<div class="ym-hide-content"><Field label="Тип питания" name="diet" as="select" value={q.diet} options={choices(data.diets, 'любой')} /></div>
			<Field label="Есть вариант" name="without" as="select" value={q.without} options={choices(data.kinds, 'любой')} />
			<Field label="Готовить не дольше, минут" name="max_minutes" inputmode="numeric" value={q.max_minutes ?? ''} />
			<div class="sporty-filter">
				<Check name="sporty" value="1" checked={q.sporty}>Спортивные рецепты</Check>
				<p class="muted">Мало калорий и углеводов, много белка.</p>
			</div>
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
				options={[['', 'по умолчанию'], ['new', 'новое'], ['fast', 'быстрее приготовить'], ['relevance', 'по совпадению'], ['popular', 'популярные'], ['liked', 'любимые'], ...(data.signed_in ? [['match', 'сначала подходящие вам'] as [string, string]] : [])]} /></div>
			{#if !live}<button class="btn" type="submit">Найти</button>{/if}
			<a class="btn btn-secondary" href="/catalog">Сбросить</a>
		</div>
		</div>
	</form>

	{#if data.found.personal}
		<p class="ym-hide-content" style="margin-top: 1rem">
			Рецепты, которые вам не подходят по анкете, скрыты. <a href={data.show_all_link}>Показать всё</a>
			{#if data.query.have}<br /><span class="muted">Продукты из «Что приготовить из того, что есть» анкета не запрещает: вдруг вы готовите не для себя.</span>{/if}
		</p>
	{/if}

	{#if data.signed_in && data.taste_left && q.sort === 'match'}
		<p style="margin-top: 1rem" role="status">{missing(data.taste_left)}, и сможем поставить подходящие вам вперёд. Пока показываем новое. <a href="/my/taste">Рассказать о вкусе сразу</a></p>
	{/if}

	<p class="muted catalog-status" role="status" aria-live="polite">{busy ? 'Ищем…' : `Найдено: ${cards.length}${nextUrl ? '+' : ''}`}</p>
	<div class={['grid', 'catalog-results', { loading: busy }]} style="margin-top: 0.75rem">
		{#each cards as card (card.slug)}
			<a class="dish" href="/recipe/{card.slug}/">
				<h3>{card.title}</h3>
				<div class="meta">
					<MatchChip percent={card.match} />
					{#if card.minutes}<span>⏱ {lasting(card.minutes)}</span>{/if}
					{#if card.cuisine}<span>{card.cuisine}</span>{/if}
					<span>{num(Math.round(card.kcal))} ккал на порцию</span>
					{#if card.have}<span>есть {card.have}</span>{/if}
					{#if card.likes}<span title="Лайков">♡ {card.likes}</span>{/if}
					{#if card.views}<span title="Просмотров">👁 {card.views}</span>{/if}
				</div>
				{#if card.swaps.length}<span class="swap-note ym-hide-content">С заменой: {card.swaps.join('; ')}</span>{/if}
				{#if card.problems.length}<span class="field-error ym-hide-content">Вам не подходит: {card.problems.join('; ')}</span>{/if}
			</a>
		{:else}
			<p class="muted">Ничего не нашлось.</p>
		{/each}
	</div>
	{#if nextUrl}
		<p style="margin-top: 1.5rem">
			<a class="btn btn-secondary" href={nextUrl} onclick={showMore} data-goal="catalog_more" aria-busy={adding}>{adding ? 'Загружаем…' : 'Показать ещё'}</a>
		</p>
	{/if}
</main>

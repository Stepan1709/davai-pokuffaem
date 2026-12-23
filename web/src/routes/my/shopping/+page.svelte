<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import Icon from '#lib/components/Icon.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import type { ShoppingRow } from '#lib/types.js';

	let { data, form } = $props();
	const list = $derived(data.shopping);
	const empty = $derived(!list.to_buy.length && !list.bought.length);

	let sure = $state(false);
	let failed = $state(false);
	// Ticked, and the answer has not come yet: shown at once, as it is used in a shop.
	let waiting = $state<Record<string, boolean>>({});

	async function tick(row: ShoppingRow, bought: boolean, box: HTMLInputElement) {
		failed = false;
		waiting[row.key] = true;
		try {
			const reply = await fetch('/my/shopping/mark', {
				method: 'POST',
				headers: { 'content-type': 'application/json' },
				body: JSON.stringify({ key: row.key, bought })
			});
			if (!reply.ok) throw new Error(String(reply.status));
			await invalidateAll();
		} catch {
			box.checked = !bought;
			failed = true;
		} finally {
			delete waiting[row.key];
		}
	}
</script>

<svelte:head><title>Список покупок — Давай покуфаем</title></svelte:head>

{#snippet rows(items: ShoppingRow[], bought: boolean)}
	<ul class="shopping">
		{#each items as row (row.key)}
			<li>
				<label>
					<input type="checkbox" checked={bought} disabled={waiting[row.key]} onchange={(event) => tick(row, !bought, event.currentTarget)} />
					<span class="shopping-words">
						<span class="shopping-name">{row.name}</span>
						{#if row.amount}<span class="shopping-amount">{row.amount}</span>{/if}
						{#if row.recipes.length && list.recipes.length > 1}<small class="muted">{row.recipes.join(', ')}</small>{/if}
					</span>
				</label>
				<form method="post" action="?/drop">
					<input type="hidden" name="key" value={row.key} />
					<input type="hidden" name="bought" value={bought ? '1' : '0'} />
					<button class="shopping-drop" type="submit" aria-label="Убрать из списка: {row.name}" title="Убрать из списка"><Icon name="cross" /></button>
				</form>
			</li>
		{/each}
	</ul>
{/snippet}

<main class="container stack shopping-page">
	<div class="page-head"><h1>Список покупок</h1></div>
	{#if failed}<Notice>Не удалось отметить: проверьте связь и попробуйте ещё раз.</Notice>{/if}
	{#if form?.error}<Notice>{form.error}</Notice>{/if}

	{#if data.confirmed}
		<form class="row shopping-own" method="post" action="?/own" data-reset>
			<input name="name" maxlength="100" required autocomplete="off" aria-label="Что ещё купить" placeholder="Что ещё купить" />
			<button class="btn" type="submit">Добавить</button>
		</form>
	{:else}
		<p class="muted">Подтвердите почту, чтобы собирать список покупок.</p>
	{/if}

	{#if empty}
		<p class="muted">Пока пусто. Откройте рецепт в <a href="/catalog">каталоге</a> и нажмите «В список покупок» под ингредиентами.</p>
	{:else}
		<section class="card">
			{#if list.to_buy.length}{@render rows(list.to_buy, false)}{:else}<p class="shopping-all">Всё куплено!</p>{/if}
		</section>
		{#if list.bought.length}
			<section class="card" aria-labelledby="bought-title">
				<div class="row shopping-head">
					<h2 id="bought-title">Куплено</h2>
					<form method="post" action="?/clear"><input type="hidden" name="what" value="bought" /><button class="btn btn-secondary" type="submit">Убрать купленное</button></form>
				</div>
				{@render rows(list.bought, true)}
			</section>
		{/if}
		{#if list.recipes.length}
			<section class="card" aria-labelledby="recipes-title">
				<h2 id="recipes-title">Рецепты в списке</h2>
				<ul class="shopping">
					{#each list.recipes as recipe (recipe.slug)}
						<li>
							<span class="shopping-words">
								{#if recipe.title}<a href="/recipe/{recipe.slug}/?servings={recipe.servings}">{recipe.title}</a>{:else}<em class="muted">Рецепт скрыт</em>{/if}
								<small class="muted">порций: {recipe.servings}</small>
							</span>
							<form method="post" action="?/remove"><input type="hidden" name="slug" value={recipe.slug} /><button class="link-btn muted" type="submit" aria-label="Убрать продукты рецепта {recipe.title ?? ''}">Убрать</button></form>
						</li>
					{/each}
				</ul>
			</section>
		{/if}
		<div class="row">
			{#if sure}
				<span>Убрать всё, и купленное, и нет?</span>
				<form method="post" action="?/clear" onsubmit={() => (sure = false)}><input type="hidden" name="what" value="all" /><button class="btn" type="submit">Да, очистить</button></form>
				<button class="btn btn-secondary" type="button" onclick={() => (sure = false)}>Нет</button>
			{:else}
				<button class="link-btn muted" type="button" onclick={() => (sure = true)}>Очистить весь список</button>
			{/if}
		</div>
	{/if}
</main>

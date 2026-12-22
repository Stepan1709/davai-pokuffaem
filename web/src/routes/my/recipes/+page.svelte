<script lang="ts">
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import Notice from '#lib/components/Notice.svelte';
	import { matches } from '#lib/find.js';

	let { data, form } = $props();
	const sent = $derived(page.url.searchParams.get('sent'));

	// A long list gets a search by title; it needs scripts, so it shows once they run.
	const LONG = 8;
	let live = $state(false);
	onMount(() => (live = true));
	let query = $state('');
	const shown = $derived(data.rows.filter((row) => matches(row.title || 'Без названия', query)));

	function status(row: (typeof data.rows)[number]): string {
		if (row.open_state === 'submitted') return 'на проверке';
		if (row.open_state === 'returned') return 'возвращён';
		if (row.published && row.hidden) return 'скрыт';
		if (row.published) return 'опубликован' + (row.open_state ? ', есть правка' : '');
		return 'черновик';
	}
</script>

<svelte:head><title>Мои рецепты — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="page-head row" style="justify-content: space-between; align-items: center">
		<h1 style="margin: 0">Мои рецепты</h1>
		<form method="post" action="?/create"><button class="btn" type="submit">Новый рецепт</button></form>
	</div>
	{#if form?.error}<Notice>{form.error}</Notice>{/if}
	{#if sent === 'published'}<Notice kind="ok">Рецепт опубликован.</Notice>{/if}
	{#if data.unread}<p>Новых уведомлений: {data.unread}. <a href="/my/notifications">Открыть</a></p>{/if}
	{#if data.moderator}<p><a href="/admin/moderation">Модерация: скрытое по жалобам</a></p>{/if}

	{#if live && data.rows.length > LONG}
		<label class="field list-search">
			<span class="label">Найти среди своих рецептов</span>
			<input type="search" bind:value={query} placeholder="название" autocomplete="off" />
		</label>
	{/if}

	<ul class="list">
		{#each shown as row (row.recipe_id)}
			<li>
				<div class="row" style="justify-content: space-between; align-items: center">
					<div>
						<strong>{row.title || 'Без названия'}</strong>
						<span class="chip">{status(row)}</span>
						{#if row.published}
							<span class="muted row-counts">
								<span title="Просмотров">👁 {row.views}</span>
								<span title="Лайков">♡ {row.likes}</span>
								<span title="Комментариев">💬 {row.comments}</span>
							</span>
						{/if}
						{#if row.open_state === 'returned' && row.note}<br /><small class="field-error">Причина: {row.note}</small>{/if}
						<form class="visibility-form" method="post" action="?/visibility">
							<input type="hidden" name="id" value={row.recipe_id} />
							<label>
								<span>Кто видит:</span>
								<select name="visibility" onchange={(event) => event.currentTarget.form?.requestSubmit()}>
									{#each Object.entries(data.visibilities) as [code, label] (code)}
										<option value={code} selected={row.visibility === code}>{label}</option>
									{/each}
								</select>
							</label>
							<noscript><button class="btn btn-secondary" type="submit">Сохранить</button></noscript>
						</form>
					</div>
					<div class="row">
						{#if row.open_state === 'draft' || row.open_state === 'returned'}
							<a class="btn btn-secondary" href="/my/recipes/{row.recipe_id}/edit">Продолжить</a>
						{/if}
						{#if row.published && row.slug}<a class="btn btn-secondary" href="/recipe/{row.slug}/">Открыть</a>{/if}
						{#if row.published && !row.open_state}
							<form method="post" action="?/revise">
								<input type="hidden" name="id" value={row.recipe_id} />
								<button class="btn btn-secondary" type="submit">Изменить</button>
							</form>
						{/if}
					</div>
				</div>
			</li>
		{:else}
			<li class="muted">{data.rows.length ? 'Ничего не нашлось.' : 'Пока нет ни одного рецепта.'}</li>
		{/each}
	</ul>
</main>

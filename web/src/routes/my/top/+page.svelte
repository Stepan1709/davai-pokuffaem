<script lang="ts">
	import Avatar from '#lib/components/Avatar.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import TopList from '#lib/components/TopList.svelte';
	import TopQuestion from '#lib/components/TopQuestion.svelte';
	import { invalidateAll } from '$app/navigation';
	import type { Card } from '#lib/types.js';

	let { data, form } = $props();
	/** The dish that is being compared now. */
	let asked: Card | null = $state(null);
</script>

<svelte:head><title>Мой топ блюд — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="stack" style="max-width: 42rem; margin-inline: auto">
		<div class="page-head"><h1>Мой топ блюд</h1></div>
		{#if data.saved && !form}<Notice kind="ok">Сохранили.</Notice>{/if}
		{#if form?.error}<Notice>{form.error}</Notice>{/if}
		{#if asked}
			<section class="card" aria-label="Сравнение">
				<p><strong>{asked.title}</strong></p>
				{#key asked.slug}<TopQuestion slug={asked.slug} placed={invalidateAll} />{/key}
				<button class="link-btn muted" type="button" onclick={() => (asked = null)}>Закрыть</button>
			</section>
		{/if}
		{#each data.tops as top (top.code)}
			<section class="card" aria-labelledby="top-{top.code}">
				<h2 id="top-{top.code}">{top.title}</h2>
				{#if top.dishes.length}<TopList {top} />{/if}
				{#if top.waiting.length}
					<h3>Ещё не сравнили</h3>
					<ul class="top-list">
						{#each top.waiting as card (card.slug)}<li><a href="/recipe/{card.slug}/">{card.title}</a><button class="btn btn-secondary" type="button" onclick={() => { asked = card; scrollTo({ top: 0 }); }}>Сравнить</button></li>{/each}
					</ul>
				{/if}
				{#if top.bad.length}
					<details>
						<summary>Не понравилось: {top.bad.length}</summary>
						<p class="muted">Это видите только вы, всегда.</p>
						<ul class="top-list">{#each top.bad as card (card.slug)}<li><a href="/recipe/{card.slug}/">{card.title}</a></li>{/each}</ul>
					</details>
				{/if}
			</section>
		{:else}
			<section class="card"><p>Пока пусто. Отметьте «Я приготовил» на рецепте и ответьте, понравилось ли: сравним с тем, что вы готовили раньше, и блюдо займёт своё место.</p></section>
		{/each}

		<section class="card">
			<h2>Что видят другие</h2>
			<form class="form" method="post" action="?/share">
				<label class="check"><input type="checkbox" name="top" checked={data.sharing.top} /> <span>Показывать мой топ в профиле<br /><small class="muted">Только понравившиеся блюда. «Нормально» и «не понравилось» не увидит никто.</small></span></label>
				<label class="check"><input type="checkbox" name="alike" checked={data.sharing.alike} /> <span>Показывать совпадение вкусов<br /><small class="muted">Процент увидят только те, кто включил это у себя. Считаем по кухням, продуктам и видам блюд, аллергии не участвуют.</small></span></label>
				<div><button class="btn" type="submit">Сохранить</button></div>
			</form>
		</section>

		{#if data.sharing.alike}
			<section class="card">
				<h2>У кого похожий вкус</h2>
				{#if data.friends.length}
					<ul class="top-list">
						{#each data.friends as one (one.face.id)}<li><a class="person" href="/u/{one.face.handle}"><Avatar face={one.face} size={36} /><strong>{one.face.name}</strong></a><strong>{one.percent}%</strong></li>{/each}
					</ul>
				{:else}
					<p class="muted">Здесь появятся те, на кого вы подписаны и кто тоже показывает совпадение вкусов. Каждому нужно хотя бы пять отметок.</p>
				{/if}
			</section>
		{/if}
	</div>
</main>

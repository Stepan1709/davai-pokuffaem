<script lang="ts">
	import { onMount } from 'svelte';
	import Avatar from '#lib/components/Avatar.svelte';
	import { when } from '#lib/format.js';
	import LikeButton from '#lib/components/LikeButton.svelte';
	import PostCard from '#lib/components/PostCard.svelte';
	import RecipeCard from '#lib/components/RecipeCard.svelte';
	import type { Feed, FeedItem } from '#lib/server/feed.js';

	let { data } = $props();

	// Further pages are added below the first one; a new sort or a reload starts over.
	let extra = $state<FeedItem[]>([]);
	let cursor = $state('');
	let loading = $state(false);
	let failed = $state(false);
	$effect.pre(() => {
		cursor = data.feed.next_cursor;
		extra = [];
	});
	const items = $derived([...data.feed.items, ...extra]);

	async function more() {
		loading = true;
		failed = false;
		try {
			const reply = await fetch(`/feed/more?sort=${encodeURIComponent(data.feed.sort)}&cursor=${encodeURIComponent(cursor)}`);
			if (!reply.ok) throw new Error(String(reply.status));
			const next: Feed = await reply.json();
			extra = [...extra, ...next.items];
			cursor = next.next_cursor;
		} catch {
			failed = true;
		} finally {
			loading = false;
		}
	}

	// What stayed on screen for a moment counts as seen; it is sent in small batches.
	let pending = new Set<string>();
	let reported = new Set<string>();
	function flush() {
		if (!pending.size) return;
		const body = [...pending].join(',');
		pending = new Set();
		void fetch('/feed/seen', { method: 'POST', body, keepalive: true }).catch(() => {});
	}
	let observer: IntersectionObserver | undefined;
	function watching(): IntersectionObserver {
		observer ??= new IntersectionObserver(
			(entries) => {
				for (const entry of entries) {
					const key = (entry.target as HTMLElement).dataset.item;
					if (entry.isIntersecting && key && !reported.has(key)) {
						reported.add(key);
						pending.add(key);
					}
				}
			},
			{ threshold: 0.6 }
		);
		return observer;
	}
	onMount(() => {
		const timer = setInterval(flush, 3000);
		const hidden = () => document.visibilityState === 'hidden' && flush();
		document.addEventListener('visibilitychange', hidden);
		return () => {
			clearInterval(timer);
			document.removeEventListener('visibilitychange', hidden);
			observer?.disconnect();
			flush();
		};
	});
	function watch(node: HTMLElement) {
		watching().observe(node);
		return () => observer?.unobserve(node);
	}

	const SORTS = [
		['new', 'новое'],
		['popular', 'по просмотрам'],
		['liked', 'по лайкам']
	];
</script>

<svelte:head><title>Лента — Давай покуфаем</title></svelte:head>

<main class="container feed">
	<div class="feed-head">
		<h1>Лента</h1>
		{#if data.feed.mode === 'follows'}
			<nav class="feed-sorts" aria-label="Порядок">
				{#each SORTS as [value, label] (value)}
					<a href="?sort={value}" aria-current={data.feed.sort === value ? 'page' : undefined}>{label}</a>
				{/each}
			</nav>
		{/if}
	</div>

	{#if data.feed.mode === 'popular'}
		<p class="muted">
			{data.signed_in ? 'Вы ещё ни на кого не подписаны.' : 'Войдите, чтобы видеть посты тех, на кого вы подписаны.'}
			Пока здесь то, что сейчас набирает популярность.
		</p>
		{#if data.feed.suggestions.length}
			<section class="card suggestions">
				<h2>Кого почитать</h2>
				<ul>
					{#each data.feed.suggestions as face (face.id)}
						<li><a class="person" href="/u/{face.handle}"><Avatar {face} size={48} /><span><strong>{face.name}</strong><span class="muted">@{face.handle}</span></span></a></li>
					{/each}
				</ul>
			</section>
		{/if}
	{/if}

	{#if items.length}
		<div class="stack feed-items">
			{#each items as item (item.kind + item.id)}
				<div {@attach watch} data-item="{item.kind}:{item.id}">
					{#if item.post}
						<PostCard post={item.post} signedIn={data.signed_in} reasons={data.post_reasons} />
					{:else if item.recipe}
						<article class="card feed-recipe">
							<header class="post-head">
								{#if item.author}
									<a class="person" href="/u/{item.author.handle}"><Avatar face={item.author} size={40} /><span><strong>{item.author.name}</strong><span class="muted">новый рецепт</span></span></a>
								{/if}
								{#if item.at}<span class="muted post-date">{when(item.at)}</span>{/if}
							</header>
							<RecipeCard card={item.recipe} counts={false} />
							<div class="post-counts">
								<LikeButton kind="recipe" target={item.recipe.slug} likes={item.recipe.likes} liked={item.liked} signedIn={data.signed_in} />
								<span class="muted" title="Просмотров">👁 {item.recipe.views}</span>
							</div>
						</article>
					{/if}
				</div>
			{/each}
		</div>
		{#if cursor}
			<div class="feed-more">
				<button class="btn btn-secondary" type="button" onclick={more} disabled={loading}>{loading ? 'Загружаем…' : 'Показать ещё'}</button>
				{#if failed}<p class="field-error">Не удалось загрузить. Попробуйте ещё раз.</p>{/if}
			</div>
		{:else}
			<p class="muted feed-end">Это всё на сейчас.</p>
		{/if}
	{:else}
		<p class="muted">
			{data.feed.mode === 'follows' ? 'Те, на кого вы подписаны, пока ничего не публиковали.' : 'Пока здесь пусто.'}
			<a href="/people">Найти людей</a>
		</p>
	{/if}
</main>

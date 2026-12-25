<script lang="ts">
	import { onMount, tick } from 'svelte';
	import Avatar from '#lib/components/Avatar.svelte';
	import { when } from '#lib/format.js';
	import LikeButton from '#lib/components/LikeButton.svelte';
	import ChallengeCard from '#lib/components/ChallengeCard.svelte';
	import PostCard from '#lib/components/PostCard.svelte';
	import RecipeCard from '#lib/components/RecipeCard.svelte';
	import { unique } from '#lib/unique.js';
	import type { Feed, FeedItem } from '#lib/server/feed.js';

	let { data } = $props();

	// Further pages are added below the first one; another sort starts over.
	let extra = $state<FeedItem[]>([]);
	let cursor = $state('');
	let loading = $state(false);
	let failed = $state(false);
	$effect.pre(() => {
		cursor = data.feed.next_cursor;
		extra = [];
	});
	// After a reload the first page is new, and the ones loaded before it are put back: they overlap.
	const items = $derived(unique([...data.feed.items, ...extra], (item) => item.kind + item.id));

	async function more() {
		if (loading || !cursor) return;
		loading = true;
		failed = false;
		try {
			const reply = await fetch(`/feed/more?tab=${data.feed.tab}&sort=${encodeURIComponent(data.feed.sort)}&cursor=${encodeURIComponent(cursor)}`);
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

	// The next posts are fetched while the reader is still about two screens from the end,
	// so that scrolling never stops at a button. A mark is made anew for each page: a new mark
	// is checked at once, so a short page that leaves it in view asks for the next one too.
	function nearEnd(node: HTMLElement) {
		const looking = new IntersectionObserver(
			(entries) => {
				if (entries.some((entry) => entry.isIntersecting)) void more();
			},
			{ rootMargin: '0px 0px 200% 0px' }
		);
		looking.observe(node);
		return () => looking.disconnect();
	}

	// Back from a post, the feed is as long as it was, so the place in it is found again.
	// The browser puts the page back before those posts are drawn, while it is still short,
	// so the place is kept here as well and set again once they are on the page.
	export const snapshot = {
		capture: () => ({ extra: $state.snapshot(extra), cursor, y: scrollY }),
		restore: async (value: { extra: FeedItem[]; cursor: string; y: number }) => {
			extra = value.extra;
			cursor = value.cursor;
			await tick();
			scrollTo({ top: value.y, behavior: 'instant' });
		}
	};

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
	const TABS = [
		['all', 'Вся лента'],
		['for_you', 'Для вас'],
		['popular', 'Популярное сейчас'],
		['follows', 'Подписки']
	];
	const EMPTY = {
		all: 'Пока здесь пусто.',
		for_you: 'Вы уже знаете всё, что мы могли бы посоветовать. Загляните позже.',
		popular: 'Сейчас ничего не набирает популярность.',
		follows: 'Те, на кого вы подписаны, пока ничего не публиковали.'
	};
</script>

<svelte:head><title>Лента — Давай покуфаем</title></svelte:head>

<main class="container feed">
	<div class="feed-head">
		<h1>Лента</h1>
		{#if data.feed.tab === 'follows' && data.feed.follows}
			<nav class="feed-sorts" aria-label="Порядок">
				{#each SORTS as [value, label] (value)}
					<a href="?tab=follows&sort={value}" aria-current={data.feed.sort === value ? 'page' : undefined}>{label}</a>
				{/each}
			</nav>
		{/if}
	</div>
	<nav class="feed-tabs" aria-label="Что показывать">
		{#each TABS as [value, label] (value)}
			{#if value !== 'follows' || data.signed_in}<a href={value === 'all' ? '/feed' : `/feed?tab=${value}`} aria-current={data.feed.tab === value ? 'page' : undefined}>{label}</a>{/if}
		{/each}
	</nav>

	{#if data.challenges.length}
		<div class="challenges">{#each data.challenges as challenge (challenge.id)}<ChallengeCard {challenge} />{/each}</div>
	{/if}

	{#if data.feed.tab === 'for_you' && !data.signed_in}
		<p class="muted"><a href="/auth/login?next=/feed?tab=for_you">Войдите</a>, и лента подстроится под ваш вкус. Пока здесь популярное и свежее.</p>
	{:else if data.feed.tab === 'for_you' && data.feed.cold}
		<p class="muted">Мы ещё не знаем ваш вкус, поэтому пока здесь популярное и свежее. Отмечайте «Я приготовил», ставьте лайки и добавляйте рецепты в избранное, и лента подстроится.</p>
	{:else if data.feed.tab === 'follows' && !data.feed.follows}
		<p class="muted">Вы ещё ни на кого не подписаны. Подпишитесь на авторов, и здесь будут их посты и рецепты.</p>
	{/if}
	{#if data.feed.suggestions.length && data.feed.tab !== 'all'}
		<section class="card suggestions">
			<h2>Кого почитать</h2>
			<ul>
				{#each data.feed.suggestions as face (face.id)}
					<li><a class="person" href="/u/{face.handle}"><Avatar {face} size={48} /><span><strong>{face.name}</strong><span class="muted">@{face.handle}</span></span></a></li>
				{/each}
			</ul>
		</section>
	{/if}

	{#if items.length}
		<div class="stack feed-items">
			{#each items as item (item.kind + item.id)}
				<div {@attach watch} data-item="{item.kind}:{item.id}">
					{#if item.reason}<p class="feed-reason">{item.reason}</p>{/if}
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
			{#if failed}
				<div class="feed-more">
					<p class="field-error">Не удалось загрузить продолжение.</p>
					<button class="btn btn-secondary" type="button" onclick={more} disabled={loading}>Попробовать ещё раз</button>
				</div>
			{:else}
				{#key cursor}<div class="feed-mark" aria-hidden="true" {@attach nearEnd}></div>{/key}
				{#if loading}<p class="muted feed-end" role="status">Загружаем…</p>{/if}
			{/if}
		{:else}
			<p class="muted feed-end">Это всё на сейчас.</p>
		{/if}
	{:else}
		<p class="muted">
			{EMPTY[data.feed.tab]}
			<a href="/people">Найти людей</a>
		</p>
	{/if}
</main>

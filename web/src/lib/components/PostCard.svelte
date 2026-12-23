<script lang="ts">
	/** A post: who wrote it, the text, up to four photos and the block of a recipe. */
	import type { Snippet } from 'svelte';
	import { when } from '#lib/format.js';
	import type { Post } from '#lib/types.js';
	import Avatar from './Avatar.svelte';
	import LikeButton from './LikeButton.svelte';
	import MoreMenu from './MoreMenu.svelte';
	import ReportDialog from './ReportDialog.svelte';

	let {
		post,
		link = true,
		signedIn = false,
		reasons = null,
		children
	}: {
		post: Post;
		link?: boolean;
		signedIn?: boolean;
		/** Reasons of a complaint; without them there is no menu. */
		reasons?: Record<string, string> | null;
		children?: Snippet;
	} = $props();
	let reporting = $state(false);
	const reportable = $derived(!!reasons && signedIn && !post.own);
</script>

<article class="card post">
	<header class="post-head">
		<a class="person" href="/u/{post.author.handle}">
			<Avatar face={post.author} size={40} />
			<span><strong>{post.author.name}</strong><span class="muted">@{post.author.handle}</span></span>
		</a>
		<div class="post-corner">
			{#if link}
				<a class="muted post-date" href="/p/{post.id}">{when(post.created_at)}</a>
			{:else}
				<span class="muted post-date">{when(post.created_at)}{post.edited ? ' · изменён' : ''}</span>
			{/if}
			{#if reportable}
				<MoreMenu label="Действия с постом" items={[['Пожаловаться', () => (reporting = true)]]} />
			{/if}
		</div>
	</header>
	{#if reportable && reasons}
		<ReportDialog bind:open={reporting} {reasons} what="пост" action="/p/{post.id}?/report" />
	{/if}
	{#if post.text}<p class="post-text">{post.text}</p>{/if}
	{#if post.photos.length}
		<div class={['post-photos', `post-photos-${post.photos.length}`]}>
			{#each post.photos as photo, i (photo)}
				<img src={photo} alt="Фото {i + 1}" loading="lazy" />
			{/each}
		</div>
	{/if}
	{#if post.recipes.length}
		<div class="recipe-blocks">
			{#each post.recipes as recipe (recipe.slug)}
				<a class="recipe-block" href="/recipe/{recipe.slug}/">
					{#if recipe.photo}<img src={recipe.photo} alt="" loading="lazy" />{:else}<span class="recipe-block-empty" aria-hidden="true">🍲</span>{/if}
					<span>
						<strong>{recipe.title}</strong>
						{#if recipe.description}<span class="muted">{recipe.description}</span>{/if}
					</span>
				</a>
			{/each}
		</div>
	{/if}
	{#if link}
		<div class="post-counts">
			<LikeButton kind="post" target={post.id} likes={post.likes} liked={post.liked} {signedIn} />
			<a class="like-chip" href="/p/{post.id}#talk" title="Комментарии">💬 <span>{post.comments}</span></a>
			<span class="muted" title="Просмотров">👁 {post.views}</span>
		</div>
	{/if}
	{@render children?.()}
</article>

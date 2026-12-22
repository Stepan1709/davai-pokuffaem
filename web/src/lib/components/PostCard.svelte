<script lang="ts">
	/** A post: who wrote it, the text, up to four photos and the block of a recipe. */
	import type { Snippet } from 'svelte';
	import { when } from '#lib/format.js';
	import type { Post } from '#lib/types.js';
	import Avatar from './Avatar.svelte';

	let { post, link = true, children }: { post: Post; link?: boolean; children?: Snippet } = $props();
</script>

<article class="card post">
	<header class="post-head">
		<a class="person" href="/u/{post.author.handle}">
			<Avatar face={post.author} size={40} />
			<span><strong>{post.author.name}</strong><span class="muted">@{post.author.handle}</span></span>
		</a>
		{#if link}
			<a class="muted post-date" href="/p/{post.id}">{when(post.created_at)}</a>
		{:else}
			<span class="muted post-date">{when(post.created_at)}{post.edited ? ' · изменён' : ''}</span>
		{/if}
	</header>
	{#if post.text}<p class="post-text">{post.text}</p>{/if}
	{#if post.photos.length}
		<div class={['post-photos', `post-photos-${post.photos.length}`]}>
			{#each post.photos as photo, i (photo)}
				<img src={photo} alt="Фото {i + 1}" loading="lazy" />
			{/each}
		</div>
	{/if}
	{#if post.recipe}
		<a class="recipe-block" href="/recipe/{post.recipe.slug}/">
			{#if post.recipe.photo}<img src={post.recipe.photo} alt="" loading="lazy" />{:else}<span class="recipe-block-empty" aria-hidden="true">🍲</span>{/if}
			<span>
				<strong>{post.recipe.title}</strong>
				{#if post.recipe.description}<span class="muted">{post.recipe.description}</span>{/if}
			</span>
		</a>
	{/if}
	{#if link}
		<a class="post-counts muted" href="/p/{post.id}#talk">
			<span title="Лайков">♡ {post.likes}</span>
			<span title="Комментариев">💬 {post.comments}</span>
			<span title="Просмотров">👁 {post.views}</span>
		</a>
	{/if}
	{@render children?.()}
</article>

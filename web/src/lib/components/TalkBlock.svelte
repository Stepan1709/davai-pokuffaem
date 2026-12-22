<script lang="ts">
	/** Likes and comments under a recipe or a post. The page provides the form actions. */
	import { when } from '#lib/format.js';
	import type { Talk, TalkComment } from '#lib/types.js';
	import Avatar from './Avatar.svelte';
	import Notice from './Notice.svelte';
	import ReportForm from './ReportForm.svelte';

	let {
		talk,
		reasons,
		signedIn,
		error = '',
		own = false
	}: { talk: Talk; reasons: Record<string, string>; signedIn: boolean; error?: string; own?: boolean } = $props();

	let replying = $state<number | null>(null);
	const noun = (n: number) => (n % 10 === 1 && n % 100 !== 11 ? 'комментарий' : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? 'комментария' : 'комментариев');
</script>

{#snippet heart(liked: boolean)}
	<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M12 20.5s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.6a4.3 4.3 0 0 1 7.5 2.7c0 5.6-7.5 10.2-7.5 10.2z" fill={liked ? 'currentColor' : 'none'} stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" /></svg>
{/snippet}

{#snippet one(c: TalkComment, top: boolean)}
	<li class="comment" id="comment-{c.id}">
		<a href="/u/{c.author.handle}" class="comment-face"><Avatar face={c.author} size={top ? 36 : 28} /></a>
		<div class="comment-body">
			<div class="comment-head">
				<a href="/u/{c.author.handle}"><strong>{c.author.name}</strong></a>
				<span class="muted">{when(c.created_at)}</span>
			</div>
			<p class="comment-text">{c.text}</p>
			<div class="comment-actions">
				{#if signedIn}
					<form method="post" action={c.liked ? '?/commentUnlike' : '?/commentLike'}>
						<input type="hidden" name="comment" value={c.id} />
						<button class={['link-button', 'like', c.liked && 'liked']} type="submit" aria-pressed={c.liked} aria-label="Нравится">{@render heart(c.liked)} {c.likes || ''}</button>
					</form>
				{:else if c.likes}
					<span class="like">{@render heart(false)} {c.likes}</span>
				{/if}
				{#if talk.can_write}<button class="link-button" type="button" onclick={() => (replying = replying === c.id ? null : c.id)}>Ответить</button>{/if}
				{#if c.can_delete}
					<form method="post" action="?/commentDelete" onsubmit={(event) => { if (!confirm('Удалить комментарий вместе с ответами?')) event.preventDefault(); }}>
						<input type="hidden" name="comment" value={c.id} />
						<button class="link-button" type="submit">Удалить</button>
					</form>
				{/if}
			</div>
			{#if replying === c.id}
				<form class="comment-form" method="post" action="?/comment">
					<input type="hidden" name="reply_to" value={c.id} />
					<textarea name="text" rows="2" maxlength="1000" required aria-label="Ответ" placeholder="Ответ @{c.author.handle}"></textarea>
					<button class="btn" type="submit">Ответить</button>
				</form>
			{/if}
			{#if c.can_report}
				<ReportForm {reasons} what="комментарий" action="?/commentReport">
					<input type="hidden" name="comment" value={c.id} />
				</ReportForm>
			{/if}
			{#if c.replies.length}
				<ul class="comments replies">
					{#each c.replies as r (r.id)}{@render one(r, false)}{/each}
				</ul>
			{/if}
		</div>
	</li>
{/snippet}

<section class="card talk" id="talk">
	<div class="talk-head">
		{#if signedIn}
			<form method="post" action={talk.liked ? '?/unlike' : '?/like'}>
				<button class={['btn', 'btn-secondary', 'like', talk.liked && 'liked']} type="submit" aria-pressed={talk.liked} title={talk.liked ? 'Убрать лайк' : 'Нравится'}>
					{@render heart(talk.liked)} Нравится · {talk.likes}
				</button>
			</form>
		{:else}
			<span class="like">{@render heart(false)} {talk.likes}</span>
		{/if}
		<h2>{talk.count} {noun(talk.count)}</h2>
		<span class="muted" title="Просмотров">👁 {talk.views}</span>
		{#if own && talk.kind === 'recipe'}
			<form method="post" action={talk.comments_enabled ? '?/commentsOff' : '?/commentsOn'}>
				<button class="link-button" type="submit">{talk.comments_enabled ? 'Закрыть комментарии' : 'Открыть комментарии'}</button>
			</form>
		{/if}
	</div>
	{#if error}<Notice>{error}</Notice>{/if}
	{#if !talk.comments_enabled}
		<p class="muted">Автор закрыл комментарии.</p>
	{:else}
		{#if talk.comments.length}
			<ul class="comments">
				{#each talk.comments as c (c.id)}{@render one(c, true)}{/each}
			</ul>
		{/if}
		{#if talk.can_write}
			<form class="comment-form" method="post" action="?/comment">
				<textarea name="text" rows="3" maxlength="1000" required aria-label="Комментарий" placeholder="Ваш комментарий"></textarea>
				<button class="btn" type="submit">Отправить</button>
			</form>
		{:else if !signedIn}
			<p class="muted"><a href="/auth/login">Войдите</a>, чтобы ставить лайки и комментировать.</p>
		{:else}
			<p class="muted">Подтвердите почту, чтобы комментировать.</p>
		{/if}
	{/if}
</section>

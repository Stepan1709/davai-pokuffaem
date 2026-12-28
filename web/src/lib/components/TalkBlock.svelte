<script lang="ts">
	/** Likes and comments under a recipe or a post. The page provides the form actions. */
	import { when } from '#lib/format.js';
	import type { Talk, TalkComment } from '#lib/types.js';
	import Avatar from './Avatar.svelte';
	import LikeButton from './LikeButton.svelte';
	import Notice from './Notice.svelte';
	import MoreMenu from './MoreMenu.svelte';
	import ReportDialog from './ReportDialog.svelte';

	let {
		talk,
		target,
		reasons,
		signedIn,
		error = '',
		own = false,
		framed = true
	}: {
		talk: Talk;
		/** The slug of the recipe or the number of the post. */
		target: string | number;
		reasons: Record<string, string>;
		signedIn: boolean;
		error?: string;
		own?: boolean;
		/** Without a frame of its own, inside another block. */
		framed?: boolean;
	} = $props();

	let replying = $state<number | null>(null);
	let reporting = $state<number | null>(null);
	let reportOpen = $state(false);
	const noun = (n: number) => (n % 10 === 1 && n % 100 !== 11 ? 'комментарий' : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? 'комментария' : 'комментариев');
</script>

{#snippet one(c: TalkComment, top: boolean)}
	<li class="comment" id="comment-{c.id}">
		<a href="/u/{c.author.handle}" class="comment-face" aria-label={c.author.name}><Avatar face={c.author} size={top ? 36 : 28} /></a>
		<div class="comment-body">
			<div class="comment-head">
				<a href="/u/{c.author.handle}"><strong>{c.author.name}</strong></a>
				<span class="muted">{when(c.created_at)}</span>
				{#if c.can_report}
					<MoreMenu label="Действия с комментарием" items={[['Пожаловаться', () => { reporting = c.id; reportOpen = true; }]]} />
				{/if}
			</div>
			<p class="comment-text">{c.text}</p>
			<div class="comment-actions">
				<LikeButton kind="comment" target={c.id} likes={c.likes} liked={c.liked} {signedIn} quiet />
				{#if talk.can_write}<button class="link-button" type="button" onclick={() => (replying = replying === c.id ? null : c.id)}>Ответить</button>{/if}
				{#if c.can_delete}
					<form method="post" action="?/commentDelete" onsubmit={(event) => { if (!confirm('Удалить комментарий вместе с ответами?')) event.preventDefault(); }}>
						<input type="hidden" name="comment" value={c.id} />
						<button class="link-button" type="submit">Удалить</button>
					</form>
				{/if}
			</div>
			{#if replying === c.id}
				<form class="comment-form" method="post" action="?/comment" data-reset>
					<input type="hidden" name="reply_to" value={c.id} />
					<textarea class="ym-disable-keys" name="text" rows="2" maxlength="1000" required aria-label="Ответ" placeholder="Ответ @{c.author.handle}"></textarea>
					<button class="btn" type="submit">Ответить</button>
				</form>
			{/if}
			{#if c.replies.length}
				<ul class="comments replies">
					{#each c.replies as r (r.id)}{@render one(r, false)}{/each}
				</ul>
			{/if}
		</div>
	</li>
{/snippet}

<ReportDialog bind:open={reportOpen} {reasons} what="комментарий" action="?/commentReport" fields={{ comment: reporting ?? 0 }} />

<section class={['talk', framed && 'card']} id="talk">
	<div class="talk-head">
		<LikeButton kind={talk.kind} {target} likes={talk.likes} liked={talk.liked} {signedIn} refresh />
		<!-- The tab above already says it. -->
		<h2 class={{ 'sr-only': !framed }}>{talk.count} {noun(talk.count)}</h2>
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
			<form class="comment-form" method="post" action="?/comment" data-reset>
				<textarea class="ym-disable-keys" name="text" rows="3" maxlength="1000" required aria-label="Комментарий" placeholder="Ваш комментарий"></textarea>
				<button class="btn" type="submit">Отправить</button>
			</form>
		{:else if !signedIn}
			<p class="muted"><a href="/auth/login">Войдите</a>, чтобы ставить лайки и комментировать.</p>
		{:else}
			<p class="muted">Подтвердите почту, чтобы комментировать.</p>
		{/if}
	{/if}
</section>

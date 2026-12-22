<script lang="ts">
	import Notice from '#lib/components/Notice.svelte';
	import PostCard from '#lib/components/PostCard.svelte';
	import TalkBlock from '#lib/components/TalkBlock.svelte';

	let { data, form } = $props();
	const post = $derived(data.post);

	// Opening the page counts a view; preloading on hover does not run this, and neither does
	// loading the data again after a like or a comment.
	const id = $derived(data.post.id);
	$effect(() => {
		void fetch(`/p/${id}/seen`, { method: 'POST' }).catch(() => {});
	});
</script>

<svelte:head><title>Пост @{post.author.handle} — Давай покуфаем</title></svelte:head>

<main class="container stack post-page">
	{#if data.reported}<Notice kind="ok">Жалоба отправлена. Спасибо!</Notice>{/if}
	{#if data.hidden}<Notice kind="info">Пост скрыт после жалоб и ждёт решения модератора. Его видите только вы.</Notice>{/if}
	{#if form?.error && !form?.talk}<Notice>{form.error}</Notice>{/if}
	<PostCard {post} link={false} signedIn={!!data.session.user} reasons={data.can_report ? data.report_reasons : null}>
		{#if post.own}
			<div class="row post-actions">
				<a class="btn btn-secondary" href="/p/{post.id}/edit">Изменить</a>
				<form method="post" action="?/delete" onsubmit={(event) => { if (!confirm('Удалить пост?')) event.preventDefault(); }}>
					<button class="btn btn-secondary" type="submit">Удалить</button>
				</form>
			</div>
		{/if}
	</PostCard>
	{#if data.talk}
		<TalkBlock talk={data.talk} target={data.post.id} reasons={data.comment_reasons} signedIn={!!data.session.user} error={form?.talk ? String(form.error ?? '') : ''} />
	{/if}
</main>

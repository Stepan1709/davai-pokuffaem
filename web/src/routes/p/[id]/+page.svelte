<script lang="ts">
	import Notice from '#lib/components/Notice.svelte';
	import PostCard from '#lib/components/PostCard.svelte';
	import ReportForm from '#lib/components/ReportForm.svelte';
	import TalkBlock from '#lib/components/TalkBlock.svelte';

	let { data, form } = $props();
	const post = $derived(data.post);

	// Opening the page counts a view; preloading on hover does not run this.
	$effect(() => {
		void fetch(`/p/${post.id}/seen`, { method: 'POST' }).catch(() => {});
	});
</script>

<svelte:head><title>Пост @{post.author.handle} — Давай покуфаем</title></svelte:head>

<main class="container stack post-page">
	{#if data.reported}<Notice kind="ok">Жалоба отправлена. Спасибо!</Notice>{/if}
	{#if data.hidden}<Notice kind="info">Пост скрыт после жалоб и ждёт решения модератора. Его видите только вы.</Notice>{/if}
	{#if form?.error && !form?.talk}<Notice>{form.error}</Notice>{/if}
	<PostCard {post} link={false}>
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
		<TalkBlock talk={data.talk} reasons={data.comment_reasons} signedIn={!!data.session.user} error={form?.talk ? String(form.error ?? '') : ''} />
	{/if}
	{#if data.can_report}<ReportForm reasons={data.report_reasons} what="пост" />{/if}
</main>

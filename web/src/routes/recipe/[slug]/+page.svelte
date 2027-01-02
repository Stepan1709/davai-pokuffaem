<script lang="ts">
	import { afterNavigate } from '$app/navigation';
	import { page } from '$app/state';
	import Avatar from '#lib/components/Avatar.svelte';
	import BoardPicker from '#lib/components/BoardPicker.svelte';
	import PlanPicker from '#lib/components/PlanPicker.svelte';
	import CookedButton from '#lib/components/CookedButton.svelte';
	import CookedNote from '#lib/components/CookedNote.svelte';
	import Gallery from '#lib/components/Gallery.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import MatchBlock from '#lib/components/MatchBlock.svelte';
	import LikeButton from '#lib/components/LikeButton.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import MoreMenu from '#lib/components/MoreMenu.svelte';
	import ReportDialog from '#lib/components/ReportDialog.svelte';
	import SnapDialog from '#lib/components/SnapDialog.svelte';
	import ShoppingButton from '#lib/components/ShoppingButton.svelte';
	import TalkBlock from '#lib/components/TalkBlock.svelte';
	import Verdict from '#lib/components/Verdict.svelte';
	import RecipeArticle from '#lib/components/RecipeArticle.svelte';

	let { data, form } = $props();
	const r = $derived(data.recipe);
	const signedIn = $derived(!!data.session.user);
	let reporting = $state(false);
	let boarding = $state(false);
	let planning = $state(false);

	// Comments and photos of those who cooked take turns in one place. The address says which
	// comes first (a notice leads to a photo); a click changes it here, without loading anything.
	let chosen = $state<string | null>(null);
	const tab = $derived((chosen ?? page.url.searchParams.get('tab')) === 'cooked' ? 'cooked' : 'talk');
	let snapping = $state(false);
	afterNavigate(() => {
		chosen = null;
		// From the end of cooking step by step, straight to the photo.
		if (page.url.searchParams.has('photo') && data.gallery?.can_add) snapping = true;
	});
	function tabHref(value: string): string {
		const query = new URLSearchParams(page.url.searchParams.toString());
		query.delete('photo');
		query.set('tab', value);
		return `?${query}#under-recipe`;
	}

	// Opening the page counts a view; preloading on hover does not run this, and neither does
	// loading the data again after a like or a comment (the slug stays the same).
	const slug = $derived(data.slug);
	$effect(() => {
		void fetch(`/recipe/${encodeURIComponent(slug)}/seen`, { method: 'POST' }).catch(() => {});
	});

	// The link goes to the clipboard; where that is not allowed, the system share sheet or a prompt.
	let copied = $state(false);
	async function share() {
		const url = `${location.origin}/recipe/${data.slug}/`;
		try {
			await navigator.clipboard.writeText(url);
			copied = true;
			setTimeout(() => (copied = false), 2500);
		} catch {
			if (navigator.share) await navigator.share({ title: r.title, url }).catch(() => {});
		}
	}
</script>

<svelte:head>
	<title>{r.title} — Давай покуфаем</title>
	{#if !r.complete}<meta name="robots" content="noindex" />{/if}
	{@html '<script type="application/ld+json">' + r.markup + '</script>'}
</svelte:head>

<main class="container">
	{#if data.verdict}<Verdict verdict={data.verdict} />{/if}

	<RecipeArticle recipe={r}>
		{#snippet menu()}
			{#if data.can_report}<MoreMenu label="Действия с рецептом" items={[['Пожаловаться', () => (reporting = true)]]} />{/if}
		{/snippet}
		{#snippet actions()}
			{#if data.author}
				<a class="author" href="/u/{data.author.handle}">
					<Avatar face={data.author} size={32} />
					<span>{data.author.name}</span>
				</a>
			{/if}
				{#if data.match}<MatchBlock match={data.match} fit={data.fit} />{/if}
				<div class="row" style="margin-top: 1rem">
					<a class="btn" href="/cook/{data.slug}?servings={r.servings}">Готовить по шагам</a>
					<CookedButton slug={data.slug} cooked={data.cooked} confirmed={data.confirmed} next="/recipe/{data.slug}/" />
					{#if data.talk}<LikeButton kind="recipe" target={data.slug} likes={data.talk.talk.likes} liked={data.talk.talk.liked} {signedIn} refresh />{/if}
					<!-- Pictures in place of words; the words are in the hint and for screen readers. -->
					{#if !signedIn}
						<a class="icon-btn" href="/auth/login?next=/recipe/{data.slug}/" aria-label="Войдите, чтобы добавить в избранное" data-tip="Войдите, чтобы добавить в избранное"><Icon name="bookmark" /></a>
					{:else if data.kept}
						<form method="post" action="?/drop"><input type="hidden" name="back" value="recipe" /><button class="icon-btn on" type="submit" aria-label="Убрать из избранного" data-tip="Убрать из избранного"><Icon name="bookmarked" /></button></form>
					{:else if data.confirmed}
						<form method="post" action="?/keep"><button class="icon-btn" type="submit" aria-label="В избранное" data-tip="В избранное"><Icon name="bookmark" /></button></form>
					{/if}
					<button class={["icon-btn", copied && "tip-shown"]} type="button" data-goal="share" onclick={share} aria-label="Поделиться ссылкой" data-tip={copied ? 'Ссылка скопирована' : 'Поделиться ссылкой'}><Icon name={copied ? 'done' : 'share'} /></button>
					{#if data.confirmed}<a class="icon-btn" href="/posts/new?recipe={data.slug}" aria-label="Написать пост о рецепте" data-tip="Написать пост о рецепте"><Icon name="pen" /></a>{/if}
					{#if data.confirmed}<button class="icon-btn" type="button" onclick={() => (boarding = true)} aria-label="Добавить на доску" data-tip="Добавить на доску"><Icon name="board" /></button>{/if}
					{#if data.confirmed}<button class="icon-btn" type="button" onclick={() => (planning = true)} aria-label="Добавить в мой план" data-tip="Добавить в мой план"><Icon name="calendar" /></button>{/if}
					{#if signedIn && !data.confirmed}<span class="muted">Подтвердите почту, чтобы добавлять рецепты в избранное и отмечать приготовленное.</span>{/if}
				</div>
				<CookedNote slug={data.slug} cooked={data.cooked} />
				{#if data.gallery?.can_add}
					<p class="snap-ask"><button class="btn btn-secondary with-icon" type="button" onclick={() => (snapping = true)}><Icon name="camera" /> Показать, что получилось</button></p>
				{/if}
			{#if form?.error && !form?.talk && !form?.shopping && !form?.snap}<Notice>{form.error}</Notice>{/if}
		{/snippet}
		{#snippet underIngredients()}
			<ShoppingButton slug={data.slug} servings={r.servings} listed={data.shopping} {signedIn} confirmed={data.confirmed} error={form?.shopping ? String(form.error ?? '') : ''} />
		{/snippet}
	</RecipeArticle>

	{#if data.talk}
		<div class="card under-recipe" id="under-recipe">
			<nav class="feed-tabs" aria-label="Под рецептом">
				{#each [['talk', `Комментарии ${data.talk.talk.count}`], ['cooked', `Приготовили ${data.gallery?.count ?? 0}`]] as [value, label] (value)}
					<a href={tabHref(value)} aria-current={tab === value ? 'page' : undefined} onclick={(event) => { event.preventDefault(); chosen = value; }}>{label}</a>
				{/each}
			</nav>
			{#if tab === 'cooked'}
				{#if data.gallery}
					<Gallery gallery={data.gallery} slug={data.slug} {signedIn} error={form?.snap ? String(form.error ?? '') : ''} add={() => (snapping = true)} />
				{:else}
					<p class="muted">Не удалось загрузить фото. Обновите страницу.</p>
				{/if}
			{:else}
				<TalkBlock talk={data.talk.talk} target={data.slug} reasons={data.talk.comment_reasons} own={data.talk.own} signedIn={signedIn} error={form?.talk ? String(form.error ?? '') : ''} framed={false} />
			{/if}
		</div>
	{/if}

	{#if snapping}<SnapDialog bind:open={snapping} added={() => { chosen = 'cooked'; document.getElementById('under-recipe')?.scrollIntoView({ block: 'start' }); }} />{/if}

	{#if boarding}<BoardPicker bind:open={boarding} slug={data.slug} />{/if}
	{#if planning}<PlanPicker bind:open={planning} slug={data.slug} servings={r.servings} />{/if}
	{#if data.can_report}
		<ReportDialog bind:open={reporting} reasons={data.report_reasons ?? {}} what="рецепт" action="?/report" />
	{/if}
</main>

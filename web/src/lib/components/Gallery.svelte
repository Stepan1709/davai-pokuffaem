<script lang="ts">
	/** «Приготовили»: photos of those who cooked by this recipe. */
	import { when } from '#lib/format.js';
	import type { Gallery, Snap } from '#lib/types.js';
	import Avatar from './Avatar.svelte';
	import LikeButton from './LikeButton.svelte';
	import MoreMenu from './MoreMenu.svelte';
	import ReportDialog from './ReportDialog.svelte';

	let {
		gallery,
		slug,
		signedIn,
		error = '',
		add
	}: { gallery: Gallery; slug: string; signedIn: boolean; error?: string; /** Opens the window for a photo. */ add: () => void } = $props();

	// The first page comes with the recipe; the next ones are put after it.
	let more = $state<Snap[]>([]);
	let next = $state('');
	let busy = $state(false);
	let failed = $state(false);
	$effect.pre(() => {
		next = gallery.next;
		more = [];
	});
	const key = (snap: Snap) => snap.kind + snap.id;
	const items = $derived([...gallery.items, ...more.filter((one) => !gallery.items.some((first) => key(first) === key(one)))]);

	let reporting = $state(0);
	let reportOpen = $state(false);

	async function load() {
		busy = true;
		failed = false;
		const reply = await fetch(`/recipe/${slug}/snaps?` + new URLSearchParams({ after: next })).catch(() => null);
		if (reply?.ok) {
			const page = (await reply.json()) as Gallery;
			more = [...more, ...page.items];
			next = page.next;
		} else failed = true;
		busy = false;
	}
</script>

{#if error}<p class="field-error" role="alert">{error}</p>{/if}
{#if gallery.can_add}<div><button class="btn" type="button" onclick={add}>Добавить своё фото</button></div>{/if}
{#if items.length}
	<ul class="snaps">
		{#each items as snap (key(snap))}
			<li class="snap" id="{snap.kind}-{snap.id}">
				<a class="snap-photo" href={snap.kind === 'post' ? `/p/${snap.id}` : snap.large}>
					<img src={snap.photo} alt="Фото блюда, автор {snap.author.name}" width={snap.width} height={snap.height} loading="lazy" />
				</a>
				<div class="snap-body">
					<div class="snap-head">
						<a class="person" href="/u/{snap.author.handle}"><Avatar face={snap.author} size={32} /><span><strong>{snap.author.name}</strong><span class="muted">{when(snap.created_at)}</span></span></a>
						{#if snap.can_report}<MoreMenu label="Действия с фото" items={[['Пожаловаться', () => { reporting = snap.id; reportOpen = true; }]]} />{/if}
					</div>
					{#if snap.text}<p class="snap-text">{snap.text}</p>{/if}
					<div class="snap-foot">
						<LikeButton kind={snap.kind} target={snap.id} likes={snap.likes} liked={snap.liked} {signedIn} refresh />
						{#if snap.liked_by_author}<span class="chip">Понравилось автору</span>{/if}
						{#if snap.can_delete}
							<form method="post" action="?/snapDelete" onsubmit={(event) => { if (!confirm('Удалить фото?')) event.preventDefault(); }}>
								<input type="hidden" name="snap" value={snap.id} />
								<button class="link-button" type="submit">Удалить</button>
							</form>
						{/if}
					</div>
				</div>
			</li>
		{/each}
	</ul>
	{#if failed}<p class="field-error" role="alert">Не удалось загрузить, попробуйте ещё раз.</p>{/if}
	{#if next}<div><button class="btn btn-secondary" type="button" disabled={busy} onclick={load}>{busy ? 'Загружаем…' : 'Показать ещё'}</button></div>{/if}
{:else}
	<p class="muted">{gallery.can_add ? 'Фото пока нет. Ваше будет первым!' : signedIn ? 'Фото пока нет. Приготовьте блюдо, нажмите «Я приготовил» и покажите, что вышло.' : 'Фото пока нет. Войдите, чтобы отметить блюдо и показать своё.'}</p>
{/if}
<ReportDialog bind:open={reportOpen} reasons={gallery.reasons} what="фото" action="?/snapReport" fields={{ snap: reporting }} />

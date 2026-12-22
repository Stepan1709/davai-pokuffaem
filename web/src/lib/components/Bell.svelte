<script lang="ts">
	/** The bell in the header: sound waves while something is unread, the newest notices on a click. */
	import { afterNavigate, invalidateAll } from '$app/navigation';
	import { when } from '#lib/format.js';
	import type { Face } from '#lib/types.js';
	import Avatar from './Avatar.svelte';

	type Row = { id: number; text: string; link: string | null; created_at: string; read: boolean; actor: Face | null };

	let { unread }: { unread: number } = $props();
	let open = $state(false);
	let rows: Row[] | null = $state(null);
	let count = $derived(unread);
	let box: HTMLDetailsElement | undefined = $state();

	afterNavigate(() => (open = false));

	async function load() {
		const reply = await fetch('/my/notifications/latest');
		if (!reply.ok) return;
		const data = (await reply.json()) as { unread: number; rows: Row[] };
		rows = data.rows;
		count = data.unread;
	}

	$effect(() => {
		if (open) load();
	});

	async function readAll() {
		const reply = await fetch('/my/notifications/read', { method: 'POST' });
		if (reply.ok) {
			count = 0;
			rows = rows?.map((row) => ({ ...row, read: true })) ?? null;
			invalidateAll();
		}
	}

	function outside(event: MouseEvent) {
		if (open && box && !box.contains(event.target as Node)) open = false;
	}
</script>

<svelte:window onclick={outside} onkeydown={(event) => event.key === 'Escape' && (open = false)} />

<details class="menu bell" bind:this={box} bind:open>
	<summary aria-label={count ? `Уведомления: ${count} непрочитанных` : 'Уведомления'}>
		<svg viewBox="0 0 32 32" width="26" height="26" aria-hidden="true">
			<path class="bell-body" d="M16 5c-4.4 0-7.5 3.4-7.5 7.8v4.6L6 21.5h20l-2.5-4.1v-4.6C23.5 8.4 20.4 5 16 5Z" />
			<path class="bell-body" d="M13 23.5a3 3 0 0 0 6 0Z" />
			{#if count}
				<path class="bell-wave" d="M4.5 9.5a10 10 0 0 0 0 7" />
				<path class="bell-wave" d="M1.5 7.5a14 14 0 0 0 0 11" />
				<path class="bell-wave" d="M27.5 9.5a10 10 0 0 1 0 7" />
				<path class="bell-wave" d="M30.5 7.5a14 14 0 0 1 0 11" />
			{/if}
		</svg>
		{#if count}<span class="badge">{count > 99 ? '99+' : count}</span>{/if}
	</summary>
	<div class="menu-list bell-list">
		<div class="bell-head">
			<strong>Уведомления</strong>
			{#if count}<button class="link-button" type="button" onclick={readAll}>Прочитать все</button>{/if}
		</div>
		{#if rows === null}
			<p class="muted">Загружаем…</p>
		{:else if rows.length === 0}
			<p class="muted">Пока ничего нет.</p>
		{:else}
			<ul>
				{#each rows as row (row.id)}
					<li class={{ unread: !row.read }}>
						<a href="/my/notifications/{row.id}/open">
							{#if row.actor}<Avatar face={row.actor} size={32} />{/if}
							<span>
								<span>{row.text}</span>
								<span class="muted">{when(row.created_at)}</span>
							</span>
						</a>
					</li>
				{/each}
			</ul>
		{/if}
		<a class="bell-all" href="/my/notifications">Все уведомления</a>
	</div>
</details>

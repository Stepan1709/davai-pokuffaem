<script lang="ts">
	/** A window to call people to a board: found by a name, or sent a link that asks them to join. */
	import { invalidateAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import type { Face } from '#lib/types.js';
	import Avatar from './Avatar.svelte';

	type Found = { person: Face; status: '' | 'active' | 'invited' | 'declined' };
	let { open = $bindable(false), board }: { open?: boolean; board: number } = $props();

	const SAID = { active: 'на доске', invited: 'ждём ответа', declined: 'отказ' };
	let query = $state('');
	let followers = $state(false);
	let found: Found[] = $state([]);
	let searching = $state(false);
	let error = $state('');
	let link = $state('');
	let copied = $state(false);
	let timer: ReturnType<typeof setTimeout> | undefined;
	// Only the answer to the latest question is shown, however the replies arrive.
	let asked = 0;
	onMount(() => () => clearTimeout(timer));

	function typed() {
		clearTimeout(timer);
		timer = setTimeout(search, 300);
	}

	async function search() {
		const q = query.trim();
		const mine = ++asked;
		error = '';
		if (!q && !followers) {
			found = [];
			searching = false;
			return;
		}
		searching = true;
		const reply = await fetch(`/boards/${board}/people?` + new URLSearchParams({ q, followers: followers ? '1' : '0' })).catch(() => null);
		const data = reply?.ok ? ((await reply.json()) as { people: Found[] }) : null;
		if (mine !== asked) return;
		found = data?.people ?? [];
		if (!data) error = 'Не удалось найти, попробуйте ещё раз.';
		searching = false;
	}

	async function send(body: object): Promise<{ error?: string; link?: string } | null> {
		error = '';
		const reply = await fetch(`/boards/${board}/people`, {
			method: 'POST',
			headers: { 'content-type': 'application/json' },
			body: JSON.stringify(body)
		}).catch(() => null);
		const data = reply ? ((await reply.json().catch(() => ({}))) as { error?: string; link?: string }) : {};
		if (reply?.ok) return data;
		error = data.error ?? 'Не получилось, попробуйте ещё раз.';
		return null;
	}

	async function invite(one: Found) {
		if (!(await send({ handle: one.person.handle }))) return;
		found = found.map((other) => (other.person.id === one.person.id ? { ...other, status: 'invited' } : other));
		await invalidateAll();
	}

	async function byLink() {
		const data = await send({ link: true });
		if (!data?.link) return;
		link = `${location.origin}/boards/join/${data.link}`;
		await navigator.clipboard.writeText(link).then(
			() => (copied = true),
			// Not allowed here: the address below can be taken by hand.
			() => (error = 'Не удалось скопировать. Возьмите ссылку из поля ниже.')
		);
		setTimeout(() => (copied = false), 3000);
		await invalidateAll();
	}

	function shown(dialog: HTMLDialogElement) {
		dialog.showModal();
		const closed = () => (open = false);
		dialog.addEventListener('close', closed);
		return () => dialog.removeEventListener('close', closed);
	}
	function backdrop(event: MouseEvent) {
		if (event.target === event.currentTarget) (event.currentTarget as HTMLDialogElement).close();
	}
</script>

<dialog class="report-dialog picker-dialog" {@attach shown} onclick={backdrop} aria-labelledby="invite-title">
	<div class="form">
		<h2 id="invite-title">Пригласить на доску</h2>
		<label class="field">
			<span class="label">Ник или имя</span>
			<!-- svelte-ignore a11y_autofocus -->
			<input class="ym-disable-keys" type="search" bind:value={query} oninput={typed} placeholder="например, маша" autocomplete="off" autofocus />
		</label>
		<label class="check"><input type="checkbox" bind:checked={followers} onchange={search} /> <span>Только мои подписчики</span></label>
		<div class="picker-results" aria-live="polite">
			{#if searching}
				<p class="muted">Ищем…</p>
			{:else if found.length}
				<ul class="people-list">
					{#each found as one (one.person.id)}
						<li class="invite-row">
							<span class="person"><Avatar face={one.person} size={40} /><span><strong>{one.person.name}</strong><span class="muted">@{one.person.handle}</span></span></span>
							{#if one.status}<span class="chip">{SAID[one.status]}</span>{:else}<button class="btn btn-secondary" type="button" onclick={() => invite(one)}>Позвать</button>{/if}
						</li>
					{/each}
				</ul>
			{:else if !error && (query.trim() || followers)}
				<p class="muted">{query.trim() ? 'Никого не нашли. Проверьте ник или отправьте ссылку.' : 'Подписчиков пока нет. Отправьте ссылку.'}</p>
			{/if}
		</div>
		{#if error}<p class="field-error" role="alert">{error}</p>{/if}
		<div class="invite-link">
			<button class="btn btn-block" type="button" onclick={byLink}>{copied ? 'Скопировано' : 'Пригласить по ссылке'}</button>
			{#if link}<input class="ym-disable-keys" readonly value={link} aria-label="Ссылка-приглашение" onfocus={(event) => event.currentTarget.select()} />{/if}
			<p class="muted">Кто откроет ссылку, войдёт или зарегистрируется и сможет вступить. Закрыть её можно в настройках доски.</p>
		</div>
		<div><button class="btn btn-secondary" type="button" onclick={() => (open = false)}>Закрыть</button></div>
	</div>
</dialog>

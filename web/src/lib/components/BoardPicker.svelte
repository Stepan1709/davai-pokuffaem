<script lang="ts">
	/** On the page of a recipe: puts it on one of one's boards, or on a new one. */
	type Choice = { id: number; title: string; has: boolean };
	let { open = $bindable(false), slug }: { open?: boolean; slug: string } = $props();

	let boards: Choice[] | null = $state(null);
	let title = $state('');
	let error = $state('');
	let busy = $state(false);

	async function load() {
		const reply = await fetch(`/my/boards/for/${slug}`).catch(() => null);
		if (reply?.ok) boards = ((await reply.json()) as { boards: Choice[] }).boards;
		else error = 'Не удалось загрузить доски, попробуйте ещё раз.';
	}

	async function send(body: object) {
		if (busy) return;
		busy = true;
		error = '';
		const reply = await fetch(`/my/boards/for/${slug}`, {
			method: 'POST',
			headers: { 'content-type': 'application/json' },
			body: JSON.stringify(body)
		}).catch(() => null);
		if (reply?.ok) {
			title = '';
			await load();
		} else error = ((await reply?.json().catch(() => null)) as { error?: string } | null)?.error ?? 'Не получилось, попробуйте ещё раз.';
		busy = false;
	}

	function shown(dialog: HTMLDialogElement) {
		dialog.showModal();
		void load();
		const closed = () => (open = false);
		dialog.addEventListener('close', closed);
		return () => dialog.removeEventListener('close', closed);
	}
	function backdrop(event: MouseEvent) {
		if (event.target === event.currentTarget) (event.currentTarget as HTMLDialogElement).close();
	}
</script>

<dialog class="ym-hide-content report-dialog picker-dialog" {@attach shown} onclick={backdrop} aria-labelledby="board-title">
	<div class="form">
		<h2 id="board-title">Добавить на доску</h2>
		<div class="picker-results" aria-live="polite">
			{#if boards === null}
				{#if !error}<p class="muted">Загружаем…</p>{/if}
			{:else if boards.length}
				<ul class="people-list">
					{#each boards as board (board.id)}
						<li class="invite-row">
							<a href="/boards/{board.id}">{board.title}</a>
							{#if board.has}<span class="chip">уже там</span>{:else}<button class="btn btn-secondary" type="button" disabled={busy} onclick={() => send({ board: board.id })}>Добавить</button>{/if}
						</li>
					{/each}
				</ul>
			{:else}
				<p class="muted">Досок пока нет. Создайте первую: на неё можно позвать близких и собирать рецепты вместе.</p>
			{/if}
		</div>
		<form class="row board-new" onsubmit={(event) => { event.preventDefault(); void send({ title }); }}>
			<input class="ym-disable-keys" bind:value={title} maxlength="60" required placeholder="Новая доска, например «Новогодний стол»" aria-label="Название новой доски" />
			<button class="btn" type="submit" disabled={busy}>Создать</button>
		</form>
		{#if error}<p class="field-error" role="alert">{error}</p>{/if}
		<div><button class="btn btn-secondary" type="button" onclick={() => (open = false)}>Закрыть</button></div>
	</div>
</dialog>

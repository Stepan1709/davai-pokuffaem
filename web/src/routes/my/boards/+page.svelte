<script lang="ts">
	import Avatar from '#lib/components/Avatar.svelte';
	import BoardList from '#lib/components/BoardList.svelte';
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	const typed = $derived(form && 'title' in form ? String(form.title ?? '') : '');
</script>

<svelte:head><title>Доски — Давай покуфаем</title></svelte:head>

<main class="container stack">
	<div class="page-head"><h1>Доски</h1></div>
	<p class="muted">Соберите рецепты к празднику или на неделю вместе с близкими: каждый добавляет свои и голосует за самые желанные.</p>
	{#each data.invitations as board (board.id)}
		<section class="card board-call">
			<Avatar face={board.owner} size={44} />
			<p><strong>@{board.owner.handle}</strong> зовёт вас на доску «{board.title}»</p>
			<div class="row">
				<form method="post" action="?/accept"><input type="hidden" name="id" value={board.id} /><button class="btn" type="submit">Принять</button></form>
				<form method="post" action="?/decline"><input type="hidden" name="id" value={board.id} /><button class="btn btn-secondary" type="submit">Отказаться</button></form>
			</div>
		</section>
	{/each}
	{#if form && 'error' in form && form.error}<Notice>{form.error}</Notice>{/if}
	{#if data.confirmed}
		<form class="card form board-create" method="post" action="?/create" data-reload>
			<Field label="Название новой доски" name="title" value={typed} maxlength={60} placeholder="например, Новогодний стол" required />
			<div><button class="btn" type="submit">Создать доску</button></div>
		</form>
	{:else}
		<p>Подтвердите почту, чтобы создавать доски. <a href="/auth/pending">Получить письмо</a></p>
	{/if}
	{#if data.boards.length}<BoardList boards={data.boards} />{:else}<p class="muted">Досок пока нет.</p>{/if}
</main>

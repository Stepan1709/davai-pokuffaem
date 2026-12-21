<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	const error = $derived(form?.error ?? data.error);
</script>

<svelte:head><title>Роли — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back />
	<div class="stack" style="max-width: 44rem">
		<h1>Роли</h1>
		{#if data.saved}<Notice kind="ok">Роль назначена.</Notice>{/if}
		{#if error}<Notice>{error}</Notice>{/if}
		<form class="card form" method="post">
			<Field label="Почта пользователя" name="email" type="email" required />
			<Field label="Роль" name="role" as="select" options={Object.entries(data.roles)} />
			<div><button class="btn" type="submit">Назначить</button></div>
		</form>
		<h2>Сотрудники</h2>
		<ul class="list">
			{#each data.staff as [email, role] (email)}
				<li class="row" style="justify-content: space-between"><span>{email}</span><span class="chip">{data.roles[role] ?? role}</span></li>
			{:else}
				<li class="muted">Пока никого.</li>
			{/each}
		</ul>
	</div>
</main>

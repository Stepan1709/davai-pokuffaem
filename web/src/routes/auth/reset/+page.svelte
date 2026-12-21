<script lang="ts">
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	const error = $derived(form?.error ?? data.error);
	const token = $derived(form?.token ?? data.token);
</script>

<svelte:head><title>Новый пароль — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="card narrow stack" style="margin-inline: auto">
		<h1>Новый пароль</h1>
		<form class="form" method="post">
			<input type="hidden" name="token" value={token} />
			{#if error}<Notice>{error}</Notice>{/if}
			<Field label="Новый пароль (не короче 8 символов)" name="password" type="password" autocomplete="new-password" required />
			<button class="btn btn-block" type="submit">Сохранить</button>
		</form>
		<p><a href="/auth/forgot">Получить новую ссылку</a></p>
	</div>
</main>

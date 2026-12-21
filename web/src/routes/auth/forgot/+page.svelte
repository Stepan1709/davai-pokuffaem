<script lang="ts">
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
</script>

<svelte:head><title>Восстановление пароля — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="card narrow stack" style="margin-inline: auto">
		<h1>Восстановление пароля</h1>
		{#if data.sent}
			<Notice kind="ok">Если такая почта зарегистрирована, мы отправили на неё письмо со ссылкой.</Notice>
		{:else}
			<form class="form" method="post">
				{#if form?.error}<Notice>{form.error}</Notice>{/if}
				<Field label="Почта" name="email" type="email" autocomplete="email" required />
				<button class="btn btn-block" type="submit">Прислать ссылку</button>
			</form>
		{/if}
		<p class="muted"><a href="/auth/login">Вернуться ко входу</a></p>
	</div>
</main>

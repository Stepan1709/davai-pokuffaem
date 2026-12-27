<script lang="ts">
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import ExternalLogin from '#lib/components/ExternalLogin.svelte';
	import Still from '#lib/art/Still.svelte';

	let { data, form } = $props();
	const providers = $derived(data.session.providers);
</script>

<svelte:head><title>Вход — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="card narrow" style="margin-inline: auto">
		<h1>Вход</h1>
		{#if data.reset}<Notice kind="ok">Пароль изменён. Войдите с новым.</Notice>{/if}
		<form class="form" method="post" action="?/login{data.next ? '&next=' + encodeURIComponent(data.next) : ''}">
			{#if form?.error && !form?.widget && !form?.provider}<Notice>{form.error}</Notice>{/if}
			<Field label="Почта" name="email" type="email" autocomplete="email" value={form?.email ?? ''} required />
			<Field label="Пароль" name="password" type="password" autocomplete="current-password" required />
			<button class="btn btn-block" type="submit">Войти</button>
		</form>
		<p style="margin-top: 1rem"><a href="/auth/forgot">Забыли пароль?</a></p>

		{#if providers.length}
			<div class="divider">или</div>
			<ExternalLogin {providers} widget={form?.widget} error={form?.provider ? form.error : ''} />
		{/if}
		<p class="muted" style="margin: 1.2rem 0 0">Нет аккаунта? <a href="/auth/register{data.next ? '?next=' + encodeURIComponent(data.next) : ''}">Зарегистрироваться</a></p>
	</div>
	<div style="max-width: 11rem; margin: 2rem auto 0"><Still variant="corner" /></div>
</main>

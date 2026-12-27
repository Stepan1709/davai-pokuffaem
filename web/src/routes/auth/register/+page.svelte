<script lang="ts">
	import Field from '#lib/components/Field.svelte';
	import Check from '#lib/components/Check.svelte';
	import ExternalLogin from '#lib/components/ExternalLogin.svelte';

	let { data, form } = $props();
	const errors = $derived((form?.errors ?? {}) as Record<string, string>);
</script>

<svelte:head><title>Регистрация — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="card narrow" style="margin-inline: auto">
		<h1>Регистрация</h1>
		<form class="form" method="post" action="?/register">
			<Field label="Почта" name="email" type="email" autocomplete="email" value={form?.email ?? ''} error={errors.email} required />
			<Field label="Пароль (не короче 8 символов)" name="password" type="password" autocomplete="new-password" error={errors.password} required />
			<Check name="consent" error={errors.consent} required>Согласен(на) с <a href="/policy">политикой обработки персональных данных</a></Check>
			<button class="btn btn-block" type="submit">Зарегистрироваться</button>
		</form>
		{#if data.session.providers.length}
			<div class="divider">или</div>
			<ExternalLogin providers={data.session.providers} widget={form?.widget} error={form?.widget ? '' : (form?.error ?? '')} />
		{/if}
		<p class="muted" style="margin: 1.2rem 0 0">Уже есть аккаунт? <a href="/auth/login{data.next ? '?next=' + encodeURIComponent(data.next) : ''}">Войти</a></p>
	</div>
</main>

<script lang="ts">
	import Still from '#lib/art/Still.svelte';

	let { data, form } = $props();
	const providers = $derived(data.session.providers);
</script>

<svelte:head><title>Вход — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="card narrow" style="margin-inline: auto">
		<h1>Вход</h1>
		{#if data.reset}<p class="alert alert-ok">Пароль изменён. Войдите с новым.</p>{/if}
		<form class="form" method="post" action="?/login">
			{#if form?.error}<p class="alert" role="alert">{form.error}</p>{/if}
			<div class="field">
				<label for="email">Почта</label>
				<input id="email" name="email" type="email" autocomplete="email" value={form?.email ?? ''} required />
			</div>
			<div class="field">
				<label for="password">Пароль</label>
				<input id="password" name="password" type="password" autocomplete="current-password" required />
			</div>
			<button class="btn btn-block" type="submit">Войти</button>
		</form>
		<p style="margin-top: 1rem"><a href="/auth/forgot">Забыли пароль?</a></p>

		{#if providers.length}
			<div class="divider">или</div>
			<form class="form" method="post" action="?/external">
				<label class="check">
					<input type="checkbox" name="consent" />
					<span>Согласен с <a href="/policy">политикой обработки персональных данных</a> (нужно для нового аккаунта)</span>
				</label>
				<div class="row">
					{#each providers as provider (provider.name)}
						<button class="btn btn-secondary" type="submit" name="provider" value={provider.name}>{provider.title}</button>
					{/each}
				</div>
			</form>
		{/if}
		<p class="muted" style="margin: 1.2rem 0 0">Нет аккаунта? <a href="/auth/register">Зарегистрироваться</a></p>
	</div>
	<div style="max-width: 11rem; margin: 2rem auto 0"><Still variant="corner" /></div>
</main>

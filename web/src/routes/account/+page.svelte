<script lang="ts">
	import Notice from '#lib/components/Notice.svelte';
	import TelegramWidget from '#lib/components/TelegramWidget.svelte';

	let { data, form } = $props();
</script>

<svelte:head><title>Аккаунт — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="card stack" style="max-width: 40rem; margin-inline: auto">
		<h1>Аккаунт</h1>
		{#if data.done}<Notice kind="ok">Вход привязан.</Notice>{/if}
		{#if form?.error}<Notice>{form.error}</Notice>{/if}
		<p>Почта: <strong>{data.account_email ?? 'не указана'}</strong></p>

		<h2>Способы входа</h2>
		<ul class="list">
			{#each data.linked as [name, title] (name)}
				<li class="row" style="justify-content: space-between; align-items: center">
					<span>{name === 'email' ? 'Почта и пароль' : title}</span>
					{#if data.can_unlink}
						<form method="post" action="?/unlink">
							<input type="hidden" name="provider" value={name} />
							<button class="btn btn-secondary" type="submit">Отвязать</button>
						</form>
					{/if}
				</li>
			{/each}
		</ul>

		{#if data.free.length}
			<h2>Привязать</h2>
			<p class="muted">После привязки можно входить и так, и так: это один и тот же аккаунт.</p>
			<form class="row" method="post" action="?/external">
				{#each data.free as [name, title] (name)}
					<button class="btn btn-secondary" type="submit" name="provider" value={name}>{title}</button>
				{/each}
			</form>
			{#if form?.widget}<TelegramWidget bot={form.widget.bot} authUrl={form.widget.auth_url} />{/if}
		{/if}
	</div>
</main>

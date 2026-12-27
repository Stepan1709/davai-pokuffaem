<script lang="ts">
	import Check from '#lib/components/Check.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
</script>

<svelte:head><title>Подтверждение почты — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="card narrow stack" style="margin-inline: auto">
		<h1>Подтверждение почты</h1>
		{#if data.confirmed}
			<Notice kind="ok">Почта подтверждена.</Notice>
			<a class="btn" href={data.next}>{data.next === '/' ? 'На главную' : 'Продолжить'}</a>
		{:else}
			{#if data.asked}<Notice>Чтобы продолжить, подтвердите почту.</Notice>{/if}
			<p>Мы отправили письмо на ваш адрес. Откройте ссылку из него, чтобы подтвердить почту.</p>
			{#if data.sent}<Notice kind="ok">Отправили письмо ещё раз. Оно придёт в течение нескольких минут.</Notice>{/if}
			{#if form?.error}<Notice>{form.error}</Notice>{/if}
			<form method="post" action="?/resend"><button class="btn" type="submit">Отправить письмо ещё раз</button></form>
		{/if}
		<div class="danger-zone">
			<h2>Удалить аккаунт</h2>
			<form class="form" method="post" action="?/delete">
				<Check name="confirm">Удалить аккаунт и личные данные безвозвратно</Check>
				<button class="btn btn-danger" type="submit">Удалить аккаунт</button>
			</form>
		</div>
	</div>
</main>

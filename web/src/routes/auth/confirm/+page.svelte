<script lang="ts">
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	const error = $derived(form?.error ?? data.error);
	const token = $derived(form?.token ?? data.token);
</script>

<svelte:head><title>Подтверждение почты — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="card narrow stack" style="margin-inline: auto">
		<h1>Подтверждение почты</h1>
		{#if data.done}
			<Notice kind="ok">Почта подтверждена.</Notice>
			<a class="btn" href={data.next}>{data.next === '/' ? 'На главную' : 'Продолжить'}</a>
		{:else}
			{#if error}
				<Notice>{error}</Notice>
				<p><a href="/auth/pending">Получить новое письмо</a></p>
			{/if}
			<form class="form" method="post">
				<input type="hidden" name="token" value={token} />
				<button class="btn" type="submit">Подтвердить почту</button>
			</form>
		{/if}
	</div>
</main>

<script lang="ts">
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
</script>

<svelte:head><title>Обратная связь — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="card narrow stack" style="margin-inline: auto">
		<h1>Обратная связь</h1>
		{#if data.sent}
			<Notice kind="ok">Спасибо, сообщение отправлено.</Notice>
			<a class="btn" href="/">На главную</a>
		{:else}
			<form class="form" method="post">
				{#if form?.error}<Notice>{form.error}</Notice>{/if}
				<Field label="Что вам нравится, а что нет? Что добавить на платформу, а что убрать?" name="text" as="textarea" rows={6} maxlength={2000} value={form?.values?.text ?? data.values.text} required />
				<button class="btn" type="submit">Отправить</button>
			</form>
		{/if}
	</div>
</main>

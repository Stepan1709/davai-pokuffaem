<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
</script>

<svelte:head><title>Черновик карточки — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back />
	<div class="card narrow stack" style="margin-inline: 0">
		<h1>Черновик карточки от ИИ</h1>
		{#if data.enabled}
			<p>Черновик появится в «Моих рецептах», о готовности придёт уведомление. Без вашей отправки он не публикуется.</p>
			{#if form?.error}<Notice>{form.error}</Notice>{/if}
			<form class="form" method="post">
				<Field label="Название блюда" name="title" maxlength={100} required />
				<Field label="Заметки: продукты через запятую, пожелания" name="notes" as="textarea" rows={6} maxlength={2000} />
				<div><button class="btn" type="submit">Запросить черновик</button></div>
			</form>
		{:else}
			<Notice kind="info">ИИ не подключён: черновики пока недоступны.</Notice>
		{/if}
	</div>
</main>

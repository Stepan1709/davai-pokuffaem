<script lang="ts">
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	const values = $derived((form?.values ?? data.values) as Record<string, string>);
	const errors = $derived((form?.errors ?? data.errors) as Record<string, string>);
</script>

<svelte:head><title>Предложить продукт — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="card narrow stack" style="margin-inline: auto">
		<h1>Предложить продукт</h1>
		<p>Если нужного продукта нет в справочнике, добавьте его. Рецепт с ним опубликуется после проверки.</p>
		{#if data.sent}<Notice kind="ok">Спасибо, продукт отправлен на проверку.</Notice>{/if}
		<form class="form" method="post">
			{#if form?.error && !form?.errors}<Notice>{form.error}</Notice>{/if}
			<Field label="Название" name="name" value={values.name ?? ''} error={errors.name} required />
			<p class="muted">КБЖУ на 100 г с этикетки, если знаете.</p>
			{#each data.nutrients as [key, label] (key)}
				<Field {label} name={key} inputmode="decimal" value={values[key] ?? ''} error={errors[key]} />
			{/each}
			<button class="btn" type="submit">Отправить на проверку</button>
		</form>
	</div>
</main>

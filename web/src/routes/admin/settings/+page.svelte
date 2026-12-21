<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	const values = $derived((form?.values ?? data.values) as Record<string, string | number>);
	const errors = $derived((form?.errors ?? data.errors) as Record<string, string>);
</script>

<svelte:head><title>Настройки сайта — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back />
	<div class="card form stack" style="max-width: 44rem">
		<h1>Настройки сайта</h1>
		{#if data.saved}<Notice kind="ok">Сохранено.</Notice>{/if}
		<form class="form" method="post">
			{#each data.settings as setting (setting.key)}
				{#if setting.options}
					<Field label={setting.label} name={setting.key} as="select" value={values[setting.key]} options={Object.entries(setting.options)} error={errors[setting.key]} />
				{:else}
					<Field label={setting.label} name={setting.key} inputmode="numeric" value={values[setting.key]} error={errors[setting.key]} hint="От {setting.minimum} до {setting.maximum}; по умолчанию {setting.default}." />
				{/if}
			{/each}
			<div><button class="btn" type="submit">Сохранить</button></div>
		</form>
	</div>
</main>

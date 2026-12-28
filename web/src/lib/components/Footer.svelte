<script lang="ts">
	import Still from '#lib/art/Still.svelte';

	let { analytics = false }: { analytics?: boolean } = $props();
</script>

<footer class="footer">
	<div class="strip"><Still variant="strip" /></div>
	<div class="container footer-links">
		<span>© Давай покуфаем</span>
		<a href="/feedback">Обратная связь</a>
		<a href="/policy">Политика обработки данных</a>
		{#if analytics}<button class="link-btn" type="button" onclick={() => dispatchEvent(new Event('analytics:ask'))}>Настройки аналитики</button>{/if}
	</div>
</footer>

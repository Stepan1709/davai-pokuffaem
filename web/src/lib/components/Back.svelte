<script lang="ts">
	let { href = '/admin', label = 'Админка' }: { href?: string; label?: string } = $props();
</script>

<p><a href={href}>← {label}</a></p>

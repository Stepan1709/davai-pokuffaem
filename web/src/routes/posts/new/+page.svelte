<script lang="ts">
	import PostForm from '#lib/components/PostForm.svelte';

	let { data, form } = $props();
</script>

<PostForm {data} {form} />

<script lang="ts">
	import FollowList from '#lib/components/FollowList.svelte';

	let { data } = $props();
</script>

<FollowList {data} />

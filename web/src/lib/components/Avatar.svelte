<script lang="ts">
	/** A picture of a person: the uploaded one, or a fruit on a coloured circle. */
	import Fruit from '#lib/art/Fruit.svelte';
	import type { Kind } from '#lib/art/Fruit.svelte';
	import type { Face } from '#lib/types.js';

	const KINDS: Kind[] = [
		'apple', 'pear', 'peach', 'banana', 'lemon', 'carrot', 'corn', 'pod',
		'cauliflower', 'blueberries', 'eggplant', 'pomegranate', 'plum', 'grapes', 'beet', 'cherries'
	];

	let { face, size = 40, picture }: { face: Pick<Face, 'avatar' | 'default_avatar' | 'name'>; size?: number; picture?: number } =
		$props();
	const drawn = $derived(picture ?? face.default_avatar);
</script>

{#if face.avatar && picture === undefined}
	<img class="avatar" src={face.avatar} alt="" width={size} height={size} loading="lazy" />
{:else}
	<svg class={['avatar', 'avatar-drawn', `avatar-tone-${(drawn - 1) % 4}`]} viewBox="0 0 100 100" width={size} height={size} aria-hidden="true">
		<circle cx="50" cy="50" r="50" />
		<Fruit kind={KINDS[(drawn - 1) % KINDS.length]} x={18} y={16} size={64} />
	</svg>
{/if}

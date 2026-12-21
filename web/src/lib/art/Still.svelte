<script lang="ts">
	/** A composition of fruits and vegetables: light ones for the light theme, dark for the dark. */
	import Fruit from './Fruit.svelte';

	let { variant = 'hero' }: { variant?: 'hero' | 'corner' | 'strip' } = $props();
</script>

{#if variant === 'hero'}
	<svg class="art art-light" viewBox="0 0 520 330" role="img" aria-label="Груши, яблоки, персики, бананы и овощи">
		<ellipse cx="260" cy="304" rx="228" ry="16" fill="#8a5a2b" opacity=".13" />
		<Fruit kind="cauliflower" x={30} y={104} size={128} rotate={-8} />
		<Fruit kind="corn" x={364} y={34} size={140} rotate={14} />
		<Fruit kind="carrot" x={300} y={168} size={132} rotate={-24} />
		<Fruit kind="pear" x={108} y={24} size={152} rotate={-6} />
		<Fruit kind="banana" x={40} y={160} size={165} rotate={-6} />
		<Fruit kind="apple" x={206} y={104} size={142} rotate={8} />
		<Fruit kind="peach" x={288} y={78} size={118} rotate={-10} />
		<Fruit kind="lemon" x={238} y={218} size={104} rotate={-14} />
		<Fruit kind="pod" x={400} y={186} size={110} rotate={10} />
	</svg>
	<svg class="art art-dark" viewBox="0 0 520 330" role="img" aria-label="Черника, баклажаны, гранаты, сливы и виноград">
		<ellipse cx="260" cy="304" rx="228" ry="16" fill="#0b1030" opacity=".35" />
		<Fruit kind="eggplant" x={28} y={96} size={150} rotate={-14} />
		<Fruit kind="grapes" x={372} y={36} size={140} rotate={8} />
		<Fruit kind="beet" x={306} y={176} size={124} rotate={-8} />
		<Fruit kind="plum" x={116} y={26} size={144} rotate={-6} />
		<Fruit kind="pomegranate" x={208} y={110} size={150} rotate={6} />
		<Fruit kind="cherries" x={42} y={204} size={120} rotate={-8} />
		<Fruit kind="blueberries" x={246} y={216} size={100} rotate={6} />
		<Fruit kind="plum" x={398} y={188} size={104} rotate={12} />
	</svg>
{:else if variant === 'corner'}
	<svg class="art art-light" viewBox="0 0 200 160" aria-hidden="true">
		<Fruit kind="pear" x={50} y={0} size={92} rotate={-10} />
		<Fruit kind="peach" x={0} y={62} size={84} rotate={6} />
		<Fruit kind="lemon" x={90} y={78} size={78} rotate={-14} />
		<Fruit kind="apple" x={130} y={30} size={66} rotate={14} />
	</svg>
	<svg class="art art-dark" viewBox="0 0 200 160" aria-hidden="true">
		<Fruit kind="plum" x={50} y={0} size={92} rotate={-10} />
		<Fruit kind="pomegranate" x={0} y={62} size={84} rotate={6} />
		<Fruit kind="blueberries" x={92} y={80} size={72} rotate={-8} />
		<Fruit kind="cherries" x={130} y={24} size={70} rotate={10} />
	</svg>
{:else}
	<svg class="art art-light" viewBox="0 0 1280 72" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
		{#each ['pear', 'peach', 'lemon', 'apple', 'carrot', 'banana', 'pod', 'corn', 'cauliflower', 'peach', 'pear', 'lemon', 'apple', 'carrot', 'banana', 'pod', 'corn', 'cauliflower', 'peach', 'pear'] as kind, i (i)}
			<Fruit kind={kind as 'pear'} x={8 + i * 64} y={8} size={54} rotate={i % 2 ? 8 : -8} />
		{/each}
	</svg>
	<svg class="art art-dark" viewBox="0 0 1280 72" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
		{#each ['plum', 'blueberries', 'pomegranate', 'grapes', 'beet', 'cherries', 'eggplant', 'plum', 'blueberries', 'pomegranate', 'grapes', 'beet', 'cherries', 'eggplant', 'plum', 'blueberries', 'pomegranate', 'grapes', 'beet', 'cherries'] as kind, i (i)}
			<Fruit kind={kind as 'plum'} x={8 + i * 64} y={8} size={54} rotate={i % 2 ? 8 : -8} />
		{/each}
	</svg>
{/if}

<script lang="ts">
	/** Boards as cards: what each is called, how many recipes and people are on it. */
	import { plural } from '#lib/format.js';
	import type { BoardShort } from '#lib/types.js';

	let { boards }: { boards: BoardShort[] } = $props();
</script>

<div class="grid">
	{#each boards as board (board.id)}
		<a class="dish" href="/boards/{board.id}">
			<h3>{board.title}</h3>
			<div class="meta">
				<span>{plural(board.recipes, 'рецепт', 'рецепта', 'рецептов')}</span>
				<span>{plural(board.count, 'участник', 'участника', 'участников')}</span>
				{#if board.own && board.open}<span>открытая</span>{/if}
				{#if !board.own}<span>@{board.owner.handle}</span>{/if}
			</div>
		</a>
	{/each}
</div>

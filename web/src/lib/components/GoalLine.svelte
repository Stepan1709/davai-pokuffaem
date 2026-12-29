<script lang="ts">
	/** «Цель 2027: 12 из 50» with a line; the owner also sees whether it goes by the plan. */
	import { newDishes, plan, progress } from '#lib/goal.js';
	import type { Goal, OwnGoal } from '#lib/types.js';

	let { goal, own = false }: { goal: Goal | OwnGoal; own?: boolean } = $props();
	const mine = $derived(own ? (goal as OwnGoal) : null);
</script>

<div class="goal-line">
	<p><strong>Цель {goal.year}</strong>: {#if goal.ahead}{newDishes(goal.target)}{:else}{goal.count} из {goal.target} <span class="muted">новых блюд</span>{/if}</p>
	<div class="goal-bar" role="progressbar" aria-label="Цель {goal.year}" aria-valuemin={0} aria-valuemax={goal.target} aria-valuenow={Math.min(goal.count, goal.target)}><span class={{ done: goal.done }} style:width="{progress(goal)}%"></span></div>
	{#if mine}<p class={['goal-plan', { behind: mine.lead < 0 && !mine.done && !mine.ahead }]}>{plan(mine)}{#if mine.hidden}<span class="muted"> · видите только вы</span>{/if}</p>
	{:else if goal.done}<p class="goal-plan">Цель достигнута!</p>{/if}
</div>

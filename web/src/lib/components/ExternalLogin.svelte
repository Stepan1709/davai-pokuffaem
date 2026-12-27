<script lang="ts">
	import type { Provider } from '#lib/types.js';
	import Check from './Check.svelte';
	import TelegramWidget from './TelegramWidget.svelte';

	let {
		providers,
		action = '?/external',
		consent = true,
		widget = null,
		error = ''
	}: {
		providers: Provider[];
		action?: string;
		consent?: boolean;
		widget?: { bot: string; auth_url: string } | null;
		error?: string;
	} = $props();
</script>

{#if providers.length}
	<form class="form" method="post" {action}>
		{#if error}<p class="alert" role="alert">{error}</p>{/if}
		{#if consent && providers.some((provider) => provider.ready)}
			<Check name="consent">Согласен с <a href="/policy">политикой обработки персональных данных</a> (нужно для нового аккаунта)</Check>
		{/if}
		<div class="row">
			{#each providers as provider (provider.name)}
				<button class="btn btn-secondary" type="submit" name="provider" value={provider.name}>{provider.title}</button>
			{/each}
		</div>
	</form>
	{#if widget}<TelegramWidget bot={widget.bot} authUrl={widget.auth_url} />{/if}
{/if}

<script lang="ts">
	/** The login button of Telegram: its own script puts it where this element is. */
	let { bot, authUrl }: { bot: string; authUrl: string } = $props();
	let holder: HTMLElement | undefined = $state();

	$effect(() => {
		if (!holder) return;
		const script = document.createElement('script');
		script.async = true;
		script.src = 'https://telegram.org/js/telegram-widget.js?22';
		script.dataset.telegramLogin = bot;
		script.dataset.size = 'large';
		script.dataset.authUrl = authUrl;
		script.dataset.requestAccess = 'write';
		holder.replaceChildren(script);
	});
</script>

<div bind:this={holder}></div>

import { globSync } from 'node:fs';
import adapter from '@sveltejs/adapter-node';
import { sveltekit } from '@sveltejs/kit/vite';
import type { Plugin } from 'vite';
import { defineConfig } from 'vitest/config';

// The pages and components compiled ahead, so that the first visit does not wait for them.
const CLIENT_WARM = ['./src/routes/**/*.svelte', './src/lib/**/*.svelte'];
const SSR_WARM = ['./src/routes/**/*.svelte', './src/routes/**/+*.ts', './src/lib/**/*.ts'];

/**
 * Vite compiles ahead only at start; an edit throws the compiled modules away and the next
 * visit waits for them again. After a quiet second and a half, compile them anew.
 */
function warmAfterEdits(): Plugin {
	return {
		name: 'warm-after-edits',
		apply: 'serve',
		configureServer(server) {
			let timer: ReturnType<typeof setTimeout> | undefined;
			const url = (file: string) => '/' + file.replaceAll('\\', '/').replace(/^\.\//, '');
			const warm = () => {
				const files = (patterns: string[]) => patterns.flatMap((p) => globSync(p)).filter((f) => !f.includes('.test.')).map(url);
				for (const file of files(CLIENT_WARM)) void server.environments.client.warmupRequest(file);
				for (const file of files(SSR_WARM)) void server.environments.ssr.warmupRequest(file);
			};
			server.watcher.on('change', (file) => {
				if (!/[\\/]src[\\/]/.test(file)) return;
				clearTimeout(timer);
				timer = setTimeout(warm, 1500);
			});
		}
	};
}

export default defineConfig({
	plugins: [
		sveltekit({
			compilerOptions: {
				// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},
			adapter: adapter(),
			// Scripts run only from here, so that a text slipped into a page as markup does nothing.
			// The button of Telegram is the one from outside. Pictures come from any storage.
			csp: {
				directives: {
					'script-src': ['self', 'https://telegram.org'],
					'object-src': ['none'],
					'base-uri': ['self'],
					'frame-ancestors': ['none']
				}
			}
		}),
		warmAfterEdits()
	],
	server: {
		// Files on a Windows disk do not send change events into a container.
		watch: process.env.POLL_FILES ? { usePolling: true, interval: 300 } : undefined,
		// The dev server compiles a page when it is first opened, which takes seconds on a
		// Windows disk in a container; compile the pages and components at start instead.
		warmup: { clientFiles: CLIENT_WARM, ssrFiles: SSR_WARM }
	},
	test: {
		include: ['src/**/*.test.ts'],
		environment: 'node'
	}
});

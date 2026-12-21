import adapter from '@sveltejs/adapter-node';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vitest/config';

export default defineConfig({
	plugins: [
		sveltekit({
			compilerOptions: {
				// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},
			adapter: adapter()
		})
	],
	server: {
		// Files on a Windows disk do not send change events into a container.
		watch: process.env.POLL_FILES ? { usePolling: true, interval: 300 } : undefined
	},
	test: {
		include: ['src/**/*.test.ts'],
		environment: 'node'
	}
});

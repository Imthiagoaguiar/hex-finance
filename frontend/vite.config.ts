import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { defineConfig, type Plugin } from 'vite';

/** Inicia a API em Python junto com a página e a encerra no final. */
function pythonApi(args: string[]): Plugin {
  return {
    name: 'python-api',
    apply: 'serve',
    configureServer(server) {
      const api = spawn('python3', ['-m', 'adapters.http_api', ...args], {
        cwd: fileURLToPath(new URL('../backend/src', import.meta.url)),
        stdio: 'inherit',
      });
      api.on('error', () => server.config.logger.error('Não consegui iniciar o python3.'));
      api.on('exit', (code) => {
        if (code) process.exit(code); // sem a API a página não funciona
      });
      server.httpServer?.once('close', () => api.kill());
      process.once('exit', () => api.kill());
    },
  };
}

// As portas são as de backend/src/adapters/http_api.py.
export default defineConfig(({ mode }) => {
  const demo = mode === 'demo';
  return {
    plugins: [pythonApi(demo ? ['--demo'] : [])],
    server: {
      host: '127.0.0.1',
      proxy: { '/api': `http://127.0.0.1:${demo ? 8124 : 8123}` },
    },
  };
});

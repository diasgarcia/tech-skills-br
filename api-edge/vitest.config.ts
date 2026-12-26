import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    environment: 'node',
    include: ['test/**/*.spec.ts'],
    coverage: {
      provider: 'v8',
      reporter: ['text', 'lcov'],
      include: [
        'src/service/**/*.ts',
        'src/mapper/**/*.ts',
        'src/domain/**/*.ts',
        'src/config/error-handler.ts',
      ],
      exclude: [
        'src/controller/**',
        'src/openapi/**',
        'src/config/app.config.ts',
        'src/config/cors.config.ts',
        'src/config/openapi.config.ts',
        'src/config/pages-handler.ts',
        'src/repository/**',
      ],
      thresholds: {
        lines: 100,
        branches: 100,
        functions: 100,
        statements: 100,
      },
    },
  },
});

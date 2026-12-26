import { handle } from 'hono/cloudflare-pages';
import { criarApp } from './app.config';

const app = criarApp();

export const onRequest = handle(app);

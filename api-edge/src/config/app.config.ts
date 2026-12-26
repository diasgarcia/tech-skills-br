import { swaggerUI } from '@hono/swagger-ui';
import { OpenAPIHono } from '@hono/zod-openapi';
import { criarVagaController, type AppBindings } from '../controller/vaga/vaga.controller';
import type { D1DatabaseLike } from '../repository/vaga/vaga.repository';
import { corsMiddleware } from './cors.config';
import { errorHandler, montarRespostaErro } from './error-handler';
import { OPENAPI_CONFIG } from './openapi.config';

export function criarApp(dbOverride?: D1DatabaseLike) {
  const app = new OpenAPIHono<{ Bindings: AppBindings }>({
    defaultHook: (result, c) => {
      if (!result.success) {
        const { status, corpo } = montarRespostaErro(result.error);
        return c.json(corpo, status);
      }
      return undefined;
    },
  });

  app.use('*', corsMiddleware);
  app.onError(errorHandler);

  app.route('/api/v2', criarVagaController(dbOverride));
  app.doc('/api/v2/openapi.json', OPENAPI_CONFIG);
  app.get('/api/v2/docs', swaggerUI({ url: '/api/v2/openapi.json' }));

  return app;
}

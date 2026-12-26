import { OpenAPIHono } from '@hono/zod-openapi';
import { montarRespostaErro } from '../../config/error-handler';
import { ConsultarHealthMapper } from '../../mapper/vaga/consultar-health.mapper';
import { DetalharVagaMapper } from '../../mapper/vaga/detalhar-vaga.mapper';
import { ListarFiltrosMapper } from '../../mapper/vaga/listar-filtros.mapper';
import { ListarVagasMapper } from '../../mapper/vaga/listar-vagas.mapper';
import { PaginaVagasMapper } from '../../mapper/vaga/pagina-vagas.mapper';
import {
  consultarHealthRoute,
  detalharVagaRoute,
  listarFiltrosRoute,
  listarVagasRoute,
} from '../../openapi/vaga/vaga.openapi';
import { VagaRepository, type D1DatabaseLike } from '../../repository/vaga/vaga.repository';
import { ConsultarHealthService } from '../../service/vaga/consultar-health.service';
import { DetalharVagaService } from '../../service/vaga/detalhar-vaga.service';
import { ListarFiltrosService } from '../../service/vaga/listar-filtros.service';
import { ListarVagasService } from '../../service/vaga/listar-vagas.service';
import { ValidarFiltrosVagaValidator } from '../../service/vaga/validator/validar-filtros-vaga.validator';
import { ValidarVagaExistenteValidatorService } from '../../service/vaga/validator/validar-vaga-existente.validator.service';

export interface AppBindings {
  DB: D1DatabaseLike;
}

const CACHE_PUBLICO_PADRAO = 'public, max-age=300, s-maxage=300';
const CACHE_PUBLICO_HEALTH = 'public, max-age=60, s-maxage=60';

function criarServicosVaga(db: D1DatabaseLike) {
  const repository = new VagaRepository(db);
  const listarVagasMapper = new ListarVagasMapper();

  return {
    listarVagasService: new ListarVagasService(
      repository,
      new ValidarFiltrosVagaValidator(),
      new PaginaVagasMapper(listarVagasMapper),
    ),
    detalharVagaService: new DetalharVagaService(
      new ValidarVagaExistenteValidatorService(repository),
      new DetalharVagaMapper(listarVagasMapper),
    ),
    listarFiltrosService: new ListarFiltrosService(repository, new ListarFiltrosMapper()),
    consultarHealthService: new ConsultarHealthService(repository, new ConsultarHealthMapper()),
  };
}

export function criarVagaController(dbOverride?: D1DatabaseLike) {
  const controller = new OpenAPIHono<{ Bindings: AppBindings }>({
    defaultHook: (result, c) => {
      if (!result.success) {
        const { status, corpo } = montarRespostaErro(result.error);
        return c.json(corpo, status);
      }
      return undefined;
    },
  });

  const resolverDb = (envDb?: D1DatabaseLike): D1DatabaseLike => {
    const db = dbOverride ?? envDb;
    if (!db) {
      throw new Error('Binding D1 (DB) não configurado no ambiente.');
    }
    return db;
  };

  controller.openapi(listarVagasRoute, async (c) => {
    const query = c.req.valid('query');
    const { listarVagasService } = criarServicosVaga(resolverDb(c.env?.DB));
    const resposta = await listarVagasService.executar(query);
    c.header('Cache-Control', CACHE_PUBLICO_PADRAO);
    return c.json(resposta, 200);
  });

  controller.openapi(detalharVagaRoute, async (c) => {
    const { id } = c.req.valid('param');
    const { detalharVagaService } = criarServicosVaga(resolverDb(c.env?.DB));
    const resposta = await detalharVagaService.executar(id);
    c.header('Cache-Control', CACHE_PUBLICO_PADRAO);
    return c.json(resposta, 200);
  });

  controller.openapi(listarFiltrosRoute, async (c) => {
    const { listarFiltrosService } = criarServicosVaga(resolverDb(c.env?.DB));
    const resposta = await listarFiltrosService.executar();
    c.header('Cache-Control', CACHE_PUBLICO_PADRAO);
    return c.json(resposta, 200);
  });

  controller.openapi(consultarHealthRoute, async (c) => {
    const { consultarHealthService } = criarServicosVaga(resolverDb(c.env?.DB));
    const resposta = await consultarHealthService.executar();
    c.header('Cache-Control', CACHE_PUBLICO_HEALTH);
    return c.json(resposta, 200);
  });

  return controller;
}

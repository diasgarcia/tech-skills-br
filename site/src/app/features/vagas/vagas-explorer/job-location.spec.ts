import { makeVaga } from '../../../testing/fixtures';
import { displayJobLocation } from './job-location';

describe('displayJobLocation', () => {
  it('preserva Brasil em vaga nacional e não duplica modalidade remota', () => {
    expect(
      displayJobLocation(
        makeVaga({ localidade: 'Brasil', polo: 'Nacional', modalidade: 'Remoto' }),
      ),
    ).toEqual({ place: 'Brasil', mode: 'Remoto' });

    expect(
      displayJobLocation(makeVaga({ localidade: 'Remoto', polo: 'Remoto', modalidade: 'Remoto' })),
    ).toEqual({ place: '', mode: 'Remoto' });

    expect(
      displayJobLocation(
        makeVaga({
          localidade: 'Ourinhos, SP',
          polo: 'Interior Paulista Ocidental',
          modalidade: 'Remoto',
        }),
      ),
    ).toEqual({ place: 'Ourinhos, SP', mode: 'Remoto' });
  });

  it('usa o polo quando a localidade não foi informada', () => {
    expect(
      displayJobLocation(
        makeVaga({ localidade: 'Não informado', polo: 'Nacional', modalidade: 'Remoto' }),
      ),
    ).toEqual({ place: 'Nacional', mode: 'Remoto' });
  });

  it('retorna campos vazios quando local e modalidade não existem', () => {
    expect(
      displayJobLocation(makeVaga({ localidade: null, polo: null, modalidade: null })),
    ).toEqual({
      place: '',
      mode: '',
    });
  });
});

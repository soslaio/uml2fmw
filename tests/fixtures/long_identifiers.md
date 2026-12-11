# Long identifiers

Names that make the constraints and indexes longer than the 63 characters of PostgreSQL: used by the tests of the
initial migration of the FastAPI target.

```mermaid
classDiagram
    class RegistroDeAtividadeComplementarDoCurso {
        +String descricaoDetalhadaDaAtividadeRealizada
        +String codigoDeIdentificacaoUnicoDoRegistro
    }
    class CoordenadorResponsavelPelaValidacaoDasAtividades {
        +String nomeCompletoDoCoordenador
    }
    RegistroDeAtividadeComplementarDoCurso "*" --> "1" CoordenadorResponsavelPelaValidacaoDasAtividades : coordenadorResponsavelPelaValidacao
    RegistroDeAtividadeComplementarDoCurso "*" --> "*" CoordenadorResponsavelPelaValidacaoDasAtividades : revisores
```

```yaml uml2fmw
classes:
  RegistroDeAtividadeComplementarDoCurso:
    attributes:
      codigoDeIdentificacaoUnicoDoRegistro: {unique: true, db_index: true}
      descricaoDetalhadaDaAtividadeRealizada: {db_index: true}
```

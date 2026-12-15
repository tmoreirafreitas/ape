# Estratégia de Testes

Esta referência detalha **o que provar** sobre a persistência EF nos testes. A estratégia geral (pirâmide, banco real, dados de teste, mocks) é da `ape-testes-backend` — ela governa; aqui ficam os cenários específicos do EF Core. Em caso de conflito desta referência com a `ape-testes-backend` ou com a constituição do projeto, valem a constituição e a skill de testes.

## Princípios

- **Unidade valida lógica e contratos**: `PagedList<T>`, validações de argumento, tradução de exceções do Unit of Work com dublês de `DbContext` quando viável, invariantes de domínio.
- **Integração valida realidade**: tradução SQL, mapeamento, constraints, tracking, transações, concorrência e migrations — só com o provedor real.
- **Provedor em memória não prova comportamento relacional**: EF InMemory (e SQLite no lugar de Postgres/SQL Server) não têm as mesmas constraints, tipos, isolamento nem tradução. Usá-los como "teste de integração" é bloqueante em revisão quando Docker está disponível. SQLite só é o alvo quando o projeto realmente roda em SQLite.

## 1. `PagedList<T>` e contratos de leitura

| Cenário | Tipo | O que validar |
|---|---|---|
| Construção válida | Unit | `TotalCount`, `PageNumber`, `PageSize`, `TotalPages`, `HasPreviousPage`, `HasNextPage` coerentes |
| Argumentos inválidos | Unit | itens nulos, contagem negativa, página/tamanho ≤ 0 lançam |
| Página além do fim | Unit/Integração | lista vazia com metadados corretos (`TotalPages` da contagem total) |
| Paginação no banco | Integração | página 2 retorna o segundo bloco **sem repetir nem pular** registros — ordenação determinística com desempate; provar com volume > página |
| Projeção de DTO | Integração | campos retornados são só os do DTO; entidade não materializada não é requisito observável — o SQL enxuto é conferido em revisão/dev |

## 2. Mapeamentos

| Cenário | Tipo | O que validar |
|---|---|---|
| Modelo construído | Integração | schema aplicado bate com a configuração: tabela, colunas `snake_case`, tipos/precisão, nulabilidade |
| Defaults do banco | Integração | valor omitido na inserção recebe o default do provedor (ex.: `created_at` `now()`) |
| Conversões | Integração | enum/VO gravam e relêem no formato persistido (texto, não inteiro ordinal, quando decidido) |
| Unicidade | Integração | segundo insert violando `ux_...` falha com a constraint certa |
| FK e `OnDelete` | Integração | pai com filho: delete segue a regra mapeada (`Restrict` bloqueia; cascata dentro do agregado remove as partes) |
| Check constraints | Integração | valor fora da faixa/fato caracterizado falha no banco, não só na aplicação |
| Identidade externa | Integração | `ValueGeneratedNever` (PK = FK): inserir sem gerar id próprio; id duplicado da âncora falha |

## 3. Repositórios e tracking

| Cenário | Tipo | O que validar |
|---|---|---|
| Consulta por intenção | Integração | dados retornados corretos sob filtro real (inclusive resultado vazio → `null`/lista vazia conforme o contrato) |
| Cardinalidade | Integração | `SingleOrDefault` com duplicado lança (unicidade esperada quebrada é bug visível); `Any` não materializa |
| Tracking para escrita | Integração | carregar agregado, invocar método de negócio, commitar via Unit of Work, reler em **nova sessão** e conferir o estado persistido |
| `AsNoTracking`/projeção | Integração | DTO correto; mutação no objeto retornado **não** persiste após commit (não estava rastreado) |
| Sem N+1/inflate | Integração | listagem com relacionamentos retorna conjunto correto sem duplicar raiz (explosão cartesiana) quando há coleções |
| `CancellationToken` | Integração/Unit | cancelamento interrompe a operação (`OperationCanceledException` ou término sem escrita parcial) |
| `ExecuteUpdate`/`ExecuteDelete` | Integração | só onde o desenho usa: linhas afetadas conferidas; 0 linhas quando a regra depende disso vira o erro esperado, não sucesso silencioso |

Mocks de `DbSet`/repositório verificam orquestração de caso de uso, **não** provam tradução SQL, mapeamento nem tracking. Não substitua o banco real por mock quando o comportamento sob teste é do EF ou do provedor.

## 4. Unit of Work, transações e concorrência

| Cenário | Tipo | O que validar |
|---|---|---|
| Commit único | Integração | várias escritas do caso de uso persistem juntas ou nenhuma (falha no meio não deixa escrita parcial) |
| Rollback por exceção | Integração | exceção de negócio no meio: nada do que o caso de uso preparou foi persistido |
| Violação previsível de constraint | Integração | corrida/segundo insert: erro **tipado** chega ao chamador (não `DbUpdateException` crua), estado limpo |
| Falha técnica não reconhecida | Integração/Unit | exceção vira falha técnica do projeto; não é traduzida para erro de negócio inventado |
| Transação explícita (quando existe) | Integração | commit/rollback da transação própria; participante não finaliza transação alheia |
| Concorrência otimista | Integração | duas sessões leem o mesmo agregado; a primeira grava; a segunda recebe `DbUpdateConcurrencyException` (ou o erro tipado dela) e o dado de terceiro não é sobrescrito |
| Integração externa fora da transação | Integração | chamada externa ocorre antes do commit/depois dele (outbox) — provar pela ordem dos efeitos, não por mock de `SaveChanges` |

> Concorrência e tradução de constraint só são prováveis com duas sessões reais contra o provedor real. Teste unitário com dublê pode verificar que o `EfUnitOfWork` traduz a exceção certa; não prova que o provedor a lança.

## 5. Migrations

| Cenário | Tipo | O que validar |
|---|---|---|
| Banco vazio sobe do zero | Integração | todas as migrations aplicadas em sequência (`MigrateAsync`) resultam no schema esperado |
| Migration nova sobre schema anterior | Integração | aplicar até a anterior, semear dado representativo, aplicar a nova: dados existentes tratados conforme a decisão (default/backfill) |
| Rollback | Integração | `database update <anterior>` reverte e o schema volta ao estado anterior quando o Down existe |
| Modelo × snapshot | Integração | nenhuma mudança pendente não gerada (ex.: `Database.HasPendingModelChanges()` quando disponível na versão do EF do projeto) — modelo e snapshot em sincronia |
| Revisão do gerado | Revisão | Up/Down lidos integralmente na implementação (ver [mapping-and-migrations.md](mapping-and-migrations.md)) — teste não substitui leitura do diff destrutivo |

## 6. Setup de integração com banco real

Duas formas aceitas (detalhe e preferência na `ape-testes-backend` — base réplica `<projeto>_test` no Docker ou Testcontainers efêmero com **a mesma versão** do provedor do ambiente). Em ambas:

- Aplicar schema com **`Database.MigrateAsync()`** (ou o equivalente do pipeline) no início da suíte — nunca `EnsureCreated()`, que gera o schema direto do modelo e pula exatamente as migrations que a suíte deveria validar. Migrar no setup valida a migration a cada execução, de graça.
- Isolar dados por teste (transação com rollback por teste, truncate/Respawn no setup, ou container efêmero por suíte com limpeza entre testes) e **jamais** apontar para a base de desenvolvimento — truncate de teste apaga dev.
- Connection string de teste própria (`appsettings.Testing`/variável `..._TEST`), credenciais descartáveis de teste, nunca secret real.
- Testes independentes de ordem e de estado compartilhado: identificadores únicos por teste quando a suíte roda em paralelo.

Exemplo mínimo de fixture Testcontainers (a forma completa está em [examples.md](examples.md)):

```csharp
public sealed class PostgresFixture : IAsyncLifetime
{
    private readonly PostgreSqlContainer _postgres =
        new PostgreSqlBuilder("postgres:17-alpine").Build();

    public string ConnectionString => _postgres.GetConnectionString();

    public async Task InitializeAsync()
    {
        await _postgres.StartAsync();
        var factory = new VivoraDbContextFactoryLike(ConnectionString);
        await using var context = factory.CreateDbContext();
        await context.Database.MigrateAsync();
    }

    public async Task DisposeAsync() => await _postgres.DisposeAsync();
}
```

## 7. Verificações arquiteturais

Além de testes de comportamento, a fronteira se prova por construção e por teste de arquitetura:

- Domínio/aplicação sem referência a `Microsoft.EntityFrameworkCore` (teste de arquitetura ou verificação de dependências do projeto).
- `DbContext`, `DbSet`, `IQueryable`, `EntityEntry` só aparecem em arquivos da infraestrutura — busca textual no diff não encontra uso fora dela.
- Repositórios não chamam `SaveChangesAsync` (está no Unit of Work); expedientes de execução imediata (`ExecuteUpdate`) só nos pontos justificados.
- Contexto registrado Scoped (`AddDbContext`), nunca Singleton nem instância compartilhada.

## Checklist de entrega

- [ ] `PagedList<T>` coberta em unidade (validações/metadados) e em integração (página real sem repetir/pular).
- [ ] Mapeamentos e constraints provados contra o provedor real (unicidade, FK/`OnDelete`, checks, defaults, conversões).
- [ ] Tracking/AsNoTracking provados por releitura em nova sessão; escrita grava via método de negócio da raiz.
- [ ] Unit of Work: commit único, rollback, tradução de violação previsível e de conflito de concorrência cobertos com banco real.
- [ ] Migrations: do zero, sobre schema anterior com dados, e rollback testado onde suportado.
- [ ] Setup usa `MigrateAsync` (nunca `EnsureCreated`), banco real isolado e descartável; nada de EF InMemory como "integração".

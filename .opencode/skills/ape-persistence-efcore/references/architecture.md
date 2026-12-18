# Arquitetura e Componentes

## Visão geral

A persistência com EF Core separa claramente quem define o modelo, quem executa consultas e quem consolida a transação:

| Componente | Responsabilidade | Não faz |
|---|---|---|
| `DbContext` | Sessão do EF: change tracker, modelo, conexão/transação corrente | Não declara regra de negócio; não sai da infraestrutura |
| `IEntityTypeConfiguration<T>` | Mapeamento entidade↔schema (tabela, colunas, chaves, índices, conversões) | Não executa nada; não consulta banco |
| Repositório (por raiz de agregado) | Consultas intencionais via `DbContext.Set<T>()`, materialização/projeção, adição ao tracker, minimizando round-trips e N+1 | Não chama `SaveChanges`; não expõe `IQueryable`/`Expression`/DbContext |
| `PagedList<T>` | Resultado paginado validado (itens + metadados) | Não consulta; não conhece EF |
| Unit of Work (interface interna) | Fronteira transacional do caso de uso: um `SaveChangesAsync` consolida | Não contém regra de negócio |
| `EfUnitOfWork` (infra) | Implementa o commit; traduz violações previsíveis de constraint para erro tipado | Não decide regra; não vaza detalhe do provedor para a API |
| Factory design-time | Cria o `DbContext` para `dotnet ef` sem subir a API | Não é usada em runtime |

## Fluxo detalhado

```text
HTTP Request
  -> Endpoint/Controller (valida entrada, delega; sem acesso a dados)
    -> Caso de Uso (orquestra regra e transação lógica)
      -> Repositório (interface interna; consulta intencional)
        -> DbContext.Set<Agregado>() (tracking ou AsNoTracking/projeção)
          -> EF Core (tradução SQL / change tracker)
            -> Provedor/banco
      -> Unit of Work (CommitAsync = SaveChangesAsync único)
    -> Resposta (DTO; entidade nunca sai pela API)
```

- **Leitura para DTO/resposta**: projeção com `AsNoTracking()` + `Select()` — o agregado nem é materializado (ver [querying-and-tracking.md](querying-and-tracking.md)).
- **Leitura para escrita**: agregado com tracking; o caso de uso muta pelo método de negócio da raiz e o Unit of Work consolida uma vez.
- **Escrita**: repositórios apenas adicionam/marcam no tracker (`Add`, remoção da raiz); quem commita é o Unit of Work. Exceções deliberadas (`ExecuteUpdateAsync`/`ExecuteDeleteAsync`) executam de imediato — ver a referência de consultas.

## Fronteiras

### Domínio e aplicação (camadas internas)

- Dependem das **interfaces** de repositório e de Unit of Work, definidas conforme a arquitetura adotada (domínio ou aplicação).
- Não referenciam `DbContext`, `DbSet<T>`, `IQueryable<T>`, `EntityEntry`, `SaveChanges` nem qualquer tipo do EF Core/`Microsoft.EntityFrameworkCore`.
- Não recebem `Expression<Func<T, bool>>` de consulta — filtro de repositório é intenção de negócio nomeada, não predicado LINQ (ver [querying-and-tracking.md](querying-and-tracking.md)).
- Testes de arquitetura devem bloquear essa dependência (o projeto típico já tem `tests/ArchitectureTests` para isso).

### Infraestrutura de persistência

- Contém o `DbContext` concreto, as configurações, os repositórios concretos, o `EfUnitOfWork` e a factory design-time.
- Conhece o provedor (Npgsql, SqlServer etc.), seus tipos, `RETURNING`/concorrência (`xmin` no Postgres), tradução de consultas e particularidades de migration.
- Implementações concretas nascem `internal` quando o assembly já segue esse padrão (preferência do nome do assembly sobre preferência da skill).
- Não habilita lazy loading proxies (`UseLazyLoadingProxies`) nem adiciona pacote de bulk/proxy/performance sem justificativa técnica e aprovação explícita; diretrizes de desempenho/evidências em [performance.md](performance.md).

### API/Host (composition root)

- Registra o `DbContext` e os adaptadores (`AddDbContext<TContext>` — escopo Scoped por padrão).
- Não contém consulta nem mapeamento.

## DbContext: ciclo de vida e registro

- Registrar com `AddDbContext<TContext>(options => options.UseNpgsql(...))`: **Scoped** por requisição/operação. Nunca `Singleton` (compartilharia change tracker e conexão entre requests — corrupção e vazamento entre usuários) nem instância manual compartilhada.
- Uma instância de `DbContext` **não é thread-safe e não admite operações concorrentes**: consultas paralelas sobre a mesma agregação exigem contextos separados (ver [transaction-management.md](transaction-management.md)). O EF falha ou corrompe estado quando ela recebe chamadas simultâneas.
- O acesso às entidades ocorre nos repositórios via `DbContext.Set<T>()`; o DbContext **não declara propriedades `DbSet<T>`** em código novo.
- **Projeto existente vence**: se o código já consolidou getters `DbSet` confinados à infraestrutura (ex.: `public DbSet<User> Users => Set<User>()` dentro do próprio `DbContext` de infraestrutura), preserve a convenção — consistência com o código vigente vale mais que a preferência desta skill (ver governança no `SKILL.md`). O que nunca se flexibiliza: esses getters **não saem** da infraestrutura, e DbSet novo fora do padrão do projeto exige decisão explícita, não introdução silenciosa.
- `OnModelCreating` contém apenas o registro das configurações (preferencialmente `ApplyConfigurationsFromAssembly(...)`); todo o mapeamento vive nas classes `IEntityTypeConfiguration<T>` — ver [mapping-and-migrations.md](mapping-and-migrations.md).
- Para `dotnet ef` funcionar sem subir a API (projetos com startup pesado ou sem startup), forneça `IDesignTimeDbContextFactory<TContext>` lendo a connection string de variável de ambiente, com fallback apenas para o banco local de desenvolvimento descartável. Credencial real de ambiente compartilhado nunca entra no código-fonte como fallback.

## Unit of Work

- A interface pertence à camada interna (`Task CommitAsync(CancellationToken)` ou equivalente do projeto); a implementação EF fica na infraestrutura.
- **Um `SaveChangesAsync` por caso de uso** é o padrão: os repositórios preparam o tracker; o Unit of Work consolida tudo numa única transação do provedor.
- Violações previsíveis de constraint (ex.: índice único `23505` no Postgres numa corrida de cadastro) são traduzidas pela implementação EF para o erro tipado de negócio correspondente, com rollback implícito do provedor — o caso de uso não conhece SQLSTATE nem nome de constraint. Qualquer outra falha de persistência é falha técnica: sobe como exceção técnica para o tratamento único da API, sem virar erro de negócio inventado.
- O caso de uso que só lê não chama Unit of Work.

## Repositórios

### Responsabilidades

- Traduzir intenção de negócio em consulta EF: filtro, ordenação, projeção, paginação — tudo no banco, antes da materialização.
- Escolher tracking de forma deliberada (ver referência de consultas) e materializar apenas o contrato prometido (agregado, DTO de leitura ou `PagedList<T>`).
- Minimizar round-trips e eliminar N+1: carregamento explícito e planejado, consultas em lote por ids com limite e contagem de comandos dentro do orçamento do caso de uso (ver [performance.md](performance.md) e [querying-and-tracking.md](querying-and-tracking.md)).
- Propagar `CancellationToken` em toda operação assíncrona.
- Adicionar/remover agregados no tracker; **não** chamar `SaveChangesAsync` (quem commita é o Unit of Work), salvo desenho contrário documentado do projeto.

### Contratos

- Um repositório por **raiz de agregado**; métodos nomeados pela intenção (`GetByIdAsync`, `ListByStatusAsync`, `ExistsWithEmailAsync`), nunca mecânica genérica (`GetAll`, `Find(predicate)`, `ExecuteQuery`).
- **Sem `GenericRepository<T>` indiscriminado** e sem vazar `IQueryable<T>`, `DbSet<T>` ou `Expression<Func<T, bool>>` — isso transfere a composição da consulta para fora da fronteira e quebra o encapsulamento do agregado.
- Nada de `update(campo, valor)` estilo DAO: repositório expõe agregados, não linhas de tabela (a régua tática é `../../ape-arquitetura/references/implementing-ddd.md`).

## Observabilidade

- **Habilitar** o logging de comandos do EF (`LogTo`/categorias `Microsoft.EntityFrameworkCore.*`) apenas onde o projeto já usa logging estruturado, com nível e destino definidos pela constituição/ADR — nunca por padrão verboso em produção.
- **`EnableSensitiveDataLogging()` jamais em produção** (e em dev só com justificativa registrada): ele imprime valores de parâmetros no log — senha, token, documento e dado clínico vazam. Dado pessoal/sensível em log só mascarado (requisito da `ape-seguranca` e, no VIVORA, da Premissa VI da constituição).
- Correlacionar comandos/consultas ao trace existente (OpenTelemetry/APM) por interceptores (`DbCommandInterceptor`) quando o projeto já usa OTel — nomear a operação pela intenção do repositório, anexar tags seguras (`db.system`, `db.operation`, `db.name` conforme a convenção) e não criar acoplamento rígido com um vendor.
- Métricas úteis sem custo de design: duração e volume por operação de persistência, falhas de constraint traduzidas, conflitos de concorrência.
- Em teste/dev, contagem de comandos/round-trips por operação (`DbCommandInterceptor` ou log de comandos) como evidência de ausência de N+1 e do orçamento de comandos (ver [performance.md](performance.md) e [testing-strategy.md](testing-strategy.md)); nunca logar parâmetro sensível.

## Compatibilidade e coexistência com Dapper

Quando o projeto usa EF Core e Dapper:

- Definir claramente qual mecanismo atende cada caso. Não duplicar responsabilidade sem justificativa (leitura crítica de performance ou SQL que o EF não expressa são os motivos típicos para Dapper).
- `ape-persistence-efcore` rege EF Core; `ape-persistence-dapper` rege Dapper.
- Compartilhamento de conexão/transação entre EF Core e Dapper só quando tecnicamente seguro e explicitamente configurado (mesma conexão, mesma transação, mesmo provedor — ex.: obter a conexão/transação corrente do `DbContext`). Não presumir compartilhamento automático; cada mecanismo tem seu ciclo de vida.
- Se houver risco de inconsistência (dois mecanismos lendo o mesmo agregado com lógicas divergentes), preferir um boundary claro por caso de uso e registrar a decisão em ADR.

## Decisões técnicas a registrar

Ao implementar, registre quando aplicável:

- Provedor e versão (tipos, recursos como `uuid`, `jsonb`, constraints exclusion, `xmin`).
- Convenção de acesso do projeto (`Set<T>()` em código novo; getters confinados em projeto existente).
- Estratégia de concorrência por agregado (token otimista ou não) e tratamento do conflito.
- Estratégia de Unit of Work/transação explícita (ver [transaction-management.md](transaction-management.md)).
- Estratégia de logging/interceptores e o que nunca vai para log.
- Orçamento de round-trips por operação, uso justificado de operações em massa/`AsSplitQuery`/consulta compilada e a evidência de medição (ver [performance.md](performance.md)).
- Onde a fronteira EF↔Dapper passa, quando os dois coexistem (leitura crítica de performance com evidência de medição).

# Desempenho no Acesso a Dados (EF Core)

Esta referência fixa as diretrizes de desempenho da persistência EF Core: **minimizar round-trips** e **eliminar N+1**, sem trocar corretude, consistência, encapsulamento ou as decisões de schema/arquitetura do projeto.

- Em conflito com a constituição do projeto (ex.: Premissa V — consultas, paginação e eficiência de persistência), **a constituição prevalece**.
- Regras já normativas continuam valendo: encapsulamento (ver [architecture.md](architecture.md)), tracking/projeções (ver [querying-and-tracking.md](querying-and-tracking.md)), Unit of Work/transações/concorrência (ver [transaction-management.md](transaction-management.md)) e testes (ver [testing-strategy.md](testing-strategy.md)).
- Esta referência **não** autoriza flexibilizar nenhuma restrição arquitetural nem adicionar dependência.

## 1. Princípios

- **O banco faz o trabalho pesado**: filtro, ordenação, projeção, agregação, paginação e contagem executam na origem dos dados, nunca em memória sobre coleção carregada.
- **Round-trip é custo dominante**: o volume de idas e voltas ao banco e o número de comandos por caso de uso são parte do desenho da consulta, não detalhe posterior.
- **Menos dados e menos comandos**: recuperar apenas as colunas necessárias, os relacionamentos necessários e na cardinalidade certa; evitar trazer o que não será usado.
- **Consistência não é moeda de troca**: reduzir round-trips nunca justifica remover token de concorrência, pular validação de invariante, fragmentar a atomicidade ou sobrescrever alteração de terceiro.
- **Evidência antes de otimização avançada**: consultas compiladas, SQL bruto, *split query*, extensões de bulk e ajustes finos só entram com medição e justificativa; o padrão é o EF Core bem usado, não o expediente exótico.
- **Sem novas dependências por reflexo**: pacote NuGet novo (inclusive extensão de bulk ou proxy de lazy loading) exige justificativa técnica, avaliação de impacto e aprovação explícita do usuário.

## 2. Minimizar round-trips

- **Defina o orçamento de comandos do caso de uso antes de codar**:
  - leitura simples por identidade ou existência: **1 comando**;
  - listagem paginada: **2 comandos** (`count` + página), ambos no banco, com os mesmos filtros — mais apenas as consultas de relacionamento estritamente necessárias e justificadas;
  - escrita: **um `SaveChangesAsync`** por caso de uso (via Unit of Work), mais as leituras mínimas exigidas pela regra de negócio.
- **Nunca consultar dentro de laço** (`foreach`, `Select` assíncrono, iteração sobre lista) para buscar item, pai, filho, existência ou contagem: colete os identificadores e faça **uma consulta em lote** (`Contains`/join/`GroupBy`) ou projete o relacionamento na própria consulta.
- **Agrupe escritas no tracker** e consolide num único commit: `AddRange`, alterações em vários agregados do mesmo caso de uso e `RemoveRange` quando o desenho permitir — nunca `SaveChangesAsync` por item.
- **Não reconsulte o que já está na unidade de trabalho**: a mesma instância rastreada pode ser reutilizada no caso de uso; `FindAsync`/busca local só na infraestrutura, quando o contrato do repositório permitir, e observando que a sessão devolve a instância rastreada (identity map).
- **Aproveite a consulta que já será feita**: se a regra precisa do agregado, carregue-o uma vez com o necessário para o invariante; não faça uma consulta para validar e outra para carregar o mesmo dado sem motivo.
- **Não use transação como "otimização de round-trip"**: transação explícita não reduz comandos e só existe nos casos justificados de [transaction-management.md](transaction-management.md).
- **Validações de unicidade/existência**: quando o banco é a garantia final (constraint única), a verificação antecipada é opcional e existe para mensagem amigável — a corrida ainda se resolve na constraint, sem virar laço de retry/reconsulta.
- **Lotes grandes têm limite**: operações em lote respeitam o tamanho máximo definido pelo projeto/constituição; listas de ids em `Contains` são divididas em lotes limitados, nunca um `IN` sem teto.

## 3. Leitura eficiente

- **DTO/resposta da API**: `AsNoTracking()` + projeção `Select()` com **somente os campos necessários**; a entidade não é materializada e o SQL não traz colunas que o contrato não usa.
- **Leitura informativa** (existe? conta? status?): `AnyAsync`, `CountAsync`/`LongCountAsync` ou projeção escalar no banco — não carregue entidades/coleções inteiras para decidir em memória.
- **Filtro, ordenação e projeção no banco, antes da materialização**: proibido `ToList()`/`ToArray()` antes do `Where`/`OrderBy`/`Skip`/`Take`/`Include`.
- **Sem colunas extras "por conveniência"**: não projete entidade inteira e ignore campos depois; não selecione navegação que não será lida.
- **Listagens sempre paginadas** com o tamanho padrão e o teto definido pelo projeto; ordenação determinística com desempate; `count` com os mesmos filtros, no banco (ver [querying-and-tracking.md](querying-and-tracking.md)).
- **Agregações no banco**: `Count`, `Any`, `Sum`, `Average`, `Min`, `Max`, `GroupBy` traduzidos no provedor; nunca sobre coleção já materializada.
- **Múltiplas coleções independentes**: avalie `AsSplitQuery()` para evitar explosão cartesiana e materialização duplicada da raiz; use **somente** quando a leitura realmente precisa das coleções e o número de comandos for conhecido/documentado. Para DTO, prefira projeção.
- **Projeção não traduzível é defeito**: método customizado que o provedor não traduz e roda em cliente encobre custo; confira o SQL gerado em consulta crítica (log de comandos em dev ou `ToQueryString()` em diagnóstico).
- **`AsNoTrackingWithIdentityResolution()`** é uso pontual para grafo deduplicado sem tracking, não padrão de leitura.
- **Consultas compiladas** (`EF.CompileAsyncQuery` ou equivalente) não são padrão: só com medição que demonstre ganho em consulta quente, registrado o porquê.

## 4. Inserção eficiente

- **Várias linhas = lote no tracker**: `AddRange`/`AddRangeAsync` (ou várias chamadas `Add`) e **um** `SaveChangesAsync` no fim do caso de uso. O EF Core aplica *batching* conforme o provedor e sua configuração — não force um comando por linha.
- **`AddAsync` só quando há gerador de valor assíncrono** (ex.: sequences/HiLo assíncronos). Fora disso, `Add`/`AddRange` bastam; `AddAsync` não é obrigatório por ser async e não substitui o lote.
- **Identidade fornecida pela aplicação** (quando a decisão de schema da `ape-database` define `ValueGeneratedNever`/PK aplicacional): gere o id antes do flush e evite round-trip para obtê-lo; se o provedor gera o id, leia o valor após o commit.
- **Não pré-consultar por existência** só para "garantir" unicidade se a constraint resolve e a regra não exige erro antecipado; quando o erro de negócio precisa de mensagem específica, a verificação prévia é uma consulta e a constraint continua sendo a garantia contra corrida.
- **Sem `SaveChanges` por item** e sem `AddRange` seguido de commit dentro de loop.
- **Carga massiva** só com necessidade medida e dentro do limite de lote do projeto: avalie `ExecuteUpdate`/`ExecuteDelete` para transformação em massa e, para inserção volumosa, primeiro o batching nativo do provedor; SQL bruto ou extensão de bulk exige justificativa, aprovação e as regras de `FromSql`/SQL seguro (ver [querying-and-tracking.md](querying-and-tracking.md)).

## 5. Atualização eficiente

- **Regra de negócio/invariante**: carregue o agregado com **tracking**, muta pelo método de negócio da raiz e consolide num único `SaveChangesAsync` via Unit of Work. O EF Core atualiza apenas as colunas alteradas (com o token de concorrência participando do `WHERE`).
- **Carregue só o necessário ao invariante**: não `Include` coleção que a regra não lê; para alteração que só depende da raiz, não carregue o grafo inteiro.
- **Atualização simples em massa, sem invariante/evento**: `ExecuteUpdateAsync` executa no banco sem materializar agregado, com as mesmas ressalvas de operação imediata (fora do tracker, sem eventos; transação explícita se precisar de atomicidade com o restante; conferir linhas afetadas).
- **Proibido `Update()`/`Attach()` em grafo destacado como atalho**: isso tende a marcar todas as propriedades como modificadas, produzir UPDATE mais largo que o necessário, ignorar invariantes e arriscar sobrescrever coluna que não era para mudar. Se o padrão do projeto usa `Attach`/`Update`, ele é exceção deliberada e documentada.
- **`ExecuteUpdate` não dispara interceptor de `SaveChanges`, eventos de domínio nem auditoria do change tracker**: se a auditoria/invariante depende disso, use o caminho rastreado ou garanta o efeito explicitamente no mesmo fluxo transacional.
- **Lote de atualizações**: várias entidades rastreadas alteradas no mesmo caso de uso → um único commit; atualização condicional em massa → `ExecuteUpdate`, com `Where` no banco e limite/lote definido pelo projeto.

## 6. Exclusão eficiente

- **Exclusão de agregado**: carregue a raiz com tracking (e as partes que a regra/invariante exigir) e `Remove` a raiz; cascade mapeado dentro do agregado remove as partes. **Não** consulte e delete filho por filho em laço.
- **Exclusão simples em massa, sem invariante/evento**: `ExecuteDeleteAsync` com `Where` traduzido e limite/lote definido pelo projeto; confira linhas afetadas e trate `0` quando a regra depende disso.
- **Atomicidade**: se a exclusão em massa participa de um fluxo que exige atomicidade com outra escrita, use a transação explícita de [transaction-management.md](transaction-management.md); não misture execução imediata com `SaveChanges` pendente sem esse cuidado.
- **Sem `Remove` em laço com consulta por item**: colete o que precisa remover, use relacionamento/cascade ou `ExecuteDelete` condicionado no banco.
- **Exclusão lógica** segue a decisão da `ape-database`; quando for atualização condicional em massa, valem as regras de `ExecuteUpdate`.

## 7. Eliminação de N+1

- **Lazy loading é proibido como mecanismo padrão** (não habilitar `UseLazyLoadingProxies` nem adicionar pacote de proxies). Carregamento implícito esconde comandos, quebra sob `AsNoTracking`/sessão encerrada e é bloqueante em revisão.
- **Carregamento explícito e planejado**:
  - leitura para DTO → projeção com join/subconsulta no próprio `Select()`, sem navegação preguiçosa;
  - relacionamento necessário ao agregado → `Include`/`ThenInclude` mínimo, filtrado quando só parte da coleção interessa;
  - várias coleções independentes → `AsSplitQuery()` ou consultas separadas por intenção, com número de comandos conhecido;
  - relacionamentos para uma lista de pais → **uma consulta em lote** por ids (`Contains`/join/`GroupBy`), nunca uma por pai; respeite o limite de lote;
  - relacionamento de outro agregado → referência por identidade/caso de uso, nunca navegação entre agregados (ver `../../ape-arquitetura/references/implementing-ddd.md`).
- **Detecção obrigatória**: habilite log de comandos em dev/teste ou interceptor de contagem de comandos e conte comandos por operação. **Mais de um comando por item de lista = N+1 até prova em contrário.**
- **Prova de ausência de N+1**: o teste de integração compara a contagem de comandos entre páginas com quantidades diferentes de itens retornados (ex.: 5 e 20) — mesma operação, mesmo número de comandos, independentemente do tamanho da resposta — ver [testing-strategy.md](testing-strategy.md) e exemplo em [examples.md](examples.md).
- **Nunca materialize a lista e consulte dentro do laço** para "completar" os itens; projete o necessário desde a primeira consulta ou faça a consulta em lote por chave.

## 8. Unit of Work, transações e concorrência sob a ótica de desempenho

- **Um `SaveChangesAsync` por caso de uso** é a fronteira atômica e, ao mesmo tempo, o lote natural de escrita. Repositórios preparam o tracker e não commitam.
- **Não fragmente o commit** para "economizar round-trip" nem abra transação explícita para um único `SaveChanges`; transação explícita só nos casos justificados de [transaction-management.md](transaction-management.md).
- **Transações curtas**: nenhuma integração externa demorada (HTTP, fila, SMTP) com transação/`SaveChanges` pendente; integração antes ou depois, outbox no mesmo commit quando o requisito pedir.
- **Concorrência otimista preservada**: não remova nem desligue o token de concorrência para simplificar escrita ou reduzir round-trip. Conflito é tratado explicitamente e traduzido para erro tipado; nunca sobrescrita silenciosa.
- **Retry/execution strategy** só com unidade retomável e idempotência avaliada — nunca por reflexo de resiliência; retry aumenta round-trips e só compensa com justificativa.
- **Paralelismo legítimo** usa instâncias de `DbContext` separadas/factory; nunca operações concorrentes no mesmo contexto. Isolar transação/nível de isolamento é decisão de consistência, não de desempenho.
- **N+1 não é corrigido abrindo transação nem desligando tracking**: a correção é carregamento explícito/planejado e consulta em lote.

## 9. Medição e evidências

Sem medição, "mais rápido" é opinião. Toda afirmação de desempenho precisa de evidência verificável e registrada:

- **Contagem de comandos/round-trips por operação**:
  - em teste de integração, `DbCommandInterceptor` contando comandos (`ReaderExecutingAsync`, `NonQueryExecutingAsync`, `ScalarExecutingAsync`) para a operação; asserte que o número **não cresce com a quantidade de itens retornados** (ex.: mesma contagem para páginas de 5 e 20 itens) e fique dentro do orçamento definido (ex.: listagem paginada sem relacionamento = 2 comandos);
  - em log de desenvolvimento/teste, categorias de comando do EF (`Microsoft.EntityFrameworkCore.Database.Command`) com nível adequado, sem vazar dado sensível;
  - em revisão, `ToQueryString()` da consulta crítica para conferir SQL, colunas projetadas, filtro/ordenação no banco e ausência de avaliação em cliente.
- **`EnableSensitiveDataLogging()` jamais em produção** (imprime valores de parâmetros); em dev só com justificativa registrada. Log de comandos segue a constituição e a `ape-seguranca`.
- **Métricas/observabilidade** quando o projeto já usa OpenTelemetry/APM: duração, volume e contagem de comandos por operação nomeada pela intenção do repositório; sem acoplar a vendor, e sem dado pessoal/sensível em log/trace/métrica.
- **Antes/depois documentado** para otimização relevante (o que mudou, quantos comandos/linhas antes e depois, qual evidência). Performance não se comprova por asserção de tempo frágil em teste unitário: prefira contagem de comandos determinística; benchmark de tempo, quando usado, roda em ambiente controlado e é evidência anexada, não portão instável.
- **Evidência de escrita**: teste prova que o lote do caso de uso chamou `SaveChanges` uma vez (ou que não há comando por item); o número exato de comandos SQL de um lote pode variar com o *batching* do provedor — meça quando o requisito for numérico, não presuma.
- **Sem otimização especulativa**: *split query*, consulta compilada, SQL bruto, bulk extension ou ajuste de tracking só com medição que aponte o gargalo; a evidência entra na descrição da entrega/revisão.

## 10. Restrições arquiteturais preservadas

As diretrizes de desempenho **não** flexibilizam nenhuma destas regras:

- `DbContext` e repositórios concretos permanecem exclusivamente no assembly de infraestrutura.
- `DbContext` não declara propriedades `DbSet<T>`; o acesso é por `DbContext.Set<T>()` nos repositórios.
- Proibido expor `DbContext`, `DbSet<T>`, `IQueryable<T>`, `EntityEntry` ou `Expression<Func<T, bool>>` em contratos/camadas internas.
- Sem `GenericRepository<T>` indiscriminado; um repositório por raiz de agregado com métodos nomeados pela intenção de negócio.
- Leitura para DTO/resposta usa `AsNoTracking()` + `Select()`; tracking só para agregado que será alterado/validado e persistido.
- Operações em massa (`ExecuteUpdate`/`ExecuteDelete`) e SQL via `FromSql` só onde justificado, com os riscos de tracker/invariante/atomicidade tratados; `FromSqlRaw` com entrada externa concatenada é proibido.
- Domain/aplicação não referenciam tipos do EF Core; `SaveChangesAsync` fica no Unit of Work da infraestrutura.
- Schema, índices, tipos e migrations são decididos com a `ape-database`; performance não justifica criar índice, mudar tipo ou mapeamento silenciosamente.
- Nenhum pacote NuGet novo sem justificativa técnica e aprovação explícita do usuário.
- Em projeto existente, a convenção vigente do código vence preferência de estilo, desde que não vaze EF para fora da infraestrutura.

Se uma exigência de desempenho entrar em conflito com estas regras, com a constituição ou com os ADRs: **pare e aponte o conflito**, proponha a alternativa técnica e obtenha aprovação explícita antes de mudar o desenho.

## 11. Critério de decisão interno — 7 perguntas

Antes de criar ou alterar qualquer consulta ou fluxo de persistência, responda internamente (e registre na revisão quando a decisão não for óbvia):

1. **Qual é a intenção de negócio e qual contrato de repositório a expressa?** — método nomeado pela intenção, parâmetros primitivos/VO/filtro tipado; nada de `Expression`, `IQueryable` ou `DbSet` no contrato.
2. **Quais dados são realmente necessários?** — DTO ou agregado? quais campos, relacionamentos e volume? A projeção `Select()` cobre sem trazer coluna nem navegação inútil à intenção?
3. **Tracking ou sem tracking?** — leitura/DTO/informativa → `AsNoTracking()` (projeção); alteração/invariante/persistência → tracking. Se o desenho exige tracking num caso de leitura, a finalidade está clara?
4. **Quantos round-trips o fluxo exige no mínimo e como chegar a esse mínimo?** — dá para combinar carregamentos, projetar relacionamento, usar lote (`Contains`/`AddRange`/`RemoveRange`) e consolidar escritas num único `SaveChanges`? O orçamento de comandos está definido?
5. **Há risco de N+1, explosão cartesiana ou operação em memória?** — carregamento explícito, `AsSplitQuery` só se necessário, lotes limitados; como a ausência de N+1 será provada (log/interceptor/teste com volume diferente)?
6. **Quais invariantes, atomicidade e concorrência precisam ser preservados?** — um agregado por transação quando for a regra, commit único, transação explícita só se justificada, token de concorrência e tradução de conflito/constraint; a redução de round-trips mantém tudo isso?
7. **Como o resultado será medido e provado?** — contagem de comandos igual para volume pequeno e grande, SQL conferido, teste de integração, benchmark em ambiente controlado? Sem evidência, a mudança é apenas preferência; não introduza otimização avançada sem medição.

Se a resposta de qualquer pergunta expuser conflito com constituição, ADR, agregado ou restrição arquitetural, não implemente a versão "mais rápida": ajuste o desenho ou escale a decisão com justificativa e aprovação explícita.

## 12. Critérios de aceite

Uma entrega de persistência/consulta só está conforme quando:

- [ ] Intenção de negócio expressa no contrato do repositório; nenhum `IQueryable`, `Expression`, `DbSet`, `DbContext` ou `EntityEntry` vazado; sem `GenericRepository` indiscriminado.
- [ ] `DbContext` sem propriedades `DbSet` em código novo; acesso por `Set<T>()`; implementações concretas só na infraestrutura.
- [ ] Leitura para DTO/resposta com `AsNoTracking()` + `Select()` dos campos necessários; leitura para escrita com tracking deliberado e mínimo.
- [ ] Filtro, ordenação, projeção, agregação, contagem e paginação no banco; nenhuma operação em memória sobre coleção completa.
- [ ] Listagens sempre paginadas (padrão 10; teto do projeto respeitado), com ordenação determinística e desempate; `count` com os mesmos filtros.
- [ ] Sem N+1: zero lazy loading, zero consulta por item em laço; relacionamentos carregados explicitamente/projetados; `Include` mínimo; `AsSplitQuery`/consultas separadas e lotes por ids só com número de comandos conhecido e justificado.
- [ ] Escritas agrupadas no tracker e consolidadas em **um `SaveChangesAsync`** por caso de uso via Unit of Work; repositórios não commitam; sem `SaveChanges` por item.
- [ ] `ExecuteUpdate`/`ExecuteDelete` usados só onde invariantes/eventos dispensam, com linhas afetadas conferidas, limite/lote respeitado e transação explícita quando a atomicidade exige.
- [ ] `Update`/`Attach` em grafo destacado ausente ou exceção documentada; sem sobrescrita de coluna/terceiro.
- [ ] Concorrência otimista preservada onde definida, conflito tratado e traduzido; retry só com idempotência avaliada.
- [ ] Evidência de desempenho registrada: contagem de comandos por operação (não cresce com a quantidade de itens retornados; orçamento de round-trips respeitado), SQL conferido nas consultas críticas, teste de integração cobrindo ausência de N+1 com páginas de tamanhos diferentes; sem override/flag de produção ativando log sensível.
- [ ] Nenhuma restrição arquitetural flexibilizada; nenhum pacote NuGet novo sem justificativa e aprovação explícita; nenhuma decisão de schema/index tomada fora da `ape-database`.
- [ ] Qualquer exceção a estas regras tem justificativa técnica, impacto descrito e aprovação explícita do usuário registrada.

## Anti-padrões que a revisão deve bloquear ou apontar

| Anti-padrão | Por que é defeito | Correção |
|---|---|---|
| Consultar dentro de `foreach`/`Select` assíncrono sobre lista | N+1; comandos crescem com o volume | Coletar ids e consultar em lote (`Contains`/join) ou projetar na consulta original |
| `Include` de várias coleções no mesmo comando sem `AsSplitQuery` | Explosão cartesiana, materialização duplicada | `AsSplitQuery`/consultas separadas ou projeção enxuta |
| Lazy loading habilitado | Comandos invisíveis, quebra com `AsNoTracking`/sessão fechada | Carregamento explícito; remover proxies |
| Materializar lista e filtrar/ordenar/agregar em memória | Traz volume sem limite e ignora índice do banco | `Where`/`OrderBy`/`GroupBy`/`Count` no `IQueryable` antes do `ToListAsync` |
| `SaveChangesAsync` por item em laço | Um round-trip/transação por item, lento e frágil | `AddRange`/`RemoveRange`/tracker e um commit via Unit of Work |
| `Update()`/`Attach()` em grafo destacado para "atualizar rápido" | Marca tudo como modificado, ignora invariantes e pode sobrescrever | Carregar rastreado e mutar pelo método de negócio; `ExecuteUpdate` quando em massa e justificado |
| `ExecuteUpdate`/`ExecuteDelete` dentro de fluxo que exige atomicidade sem transação explícita | Executa na hora, fora do ponto único de commit | Transação explícita ou redesenho do fluxo |
| Criar consulta com `ToList()` intermediário para "reaproveitar" | Avaliação em cliente, custo explode | Projeção/consulta única no banco |
| Adicionar pacote de bulk/proxy/compiled sem medição | Complexidade/dependência sem evidência de ganho | Medir com contagem de comandos/benchmark e obter aprovação antes |
| Contar itens em memória ou reconsultar total a cada página | Round-trip/lixo desnecessário e inconsistência | `CountAsync` com os mesmos filtros, no banco |
| Retry cego/execution strategy dentro de transação sem idempotência | Pode duplicar efeito e multiplicar round-trips | Avaliar idempotência; seguir [transaction-management.md](transaction-management.md) |
| SQL bruto sem parametrização | Injeção de SQL, além de fuga de encapsulamento | `FromSqlInterpolated`/parâmetros no repositório; seguir [querying-and-tracking.md](querying-and-tracking.md) |

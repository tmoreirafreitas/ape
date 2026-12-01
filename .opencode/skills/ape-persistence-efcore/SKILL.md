---
name: ape-persistence-efcore
description: Especialista em persistência e acesso a dados com Entity Framework Core no APE. Define e aplica padrões de DbContext, repositories, consultas, tracking, paginação, mapeamentos, migrations, transações e testes de persistência. Utilizada pela ape-backend-csharp em qualquer atividade relacionada ao EF Core.
---

# APE — Persistência e EF Core

## Responsabilidade

Implementar e revisar a camada de persistência com Entity Framework Core, respeitando a arquitetura, os ADRs, a constituição em `docs/engenharia/constitution.md` e as decisões de modelagem da `ape-database`.

Em projetos existentes, leia o código e preserve as convenções estabelecidas, salvo autorização para alterá-las.

## 1. Encapsulamento e contratos

- `DbContext` e implementações concretas de Repository permanecem exclusivamente no assembly de infraestrutura.
- `DbContext` não declara propriedades `DbSet<T>`. O acesso ocorre exclusivamente pelos repositories através de `DbContext.Set<T>()`.
- Interfaces de Repository pertencem às camadas internas, conforme a arquitetura adotada.
- Nunca exponha `DbContext`, `DbSet<T>`, `IQueryable<T>`, `EntityEntry` ou detalhes do EF Core fora da infraestrutura.
- Não utilize `GenericRepository<T>` indiscriminadamente. Prefira repositories associados às raízes de agregados.
- Não exponha `Expression<Func<T, bool>> predicate` nos contratos. Consultas devem expressar intenção de negócio, não mecanismos de implementação.
- Não permita que a persistência viole os limites ou invariantes dos agregados.

## 2. Consultas e tracking

- Consultas destinadas diretamente à composição de DTOs para a API devem utilizar `AsNoTracking()`.
- Prefira projeções com `Select()`, recuperando somente os campos necessários.
- Consultas que recuperam agregados para alteração, execução de invariantes ou persistência devem utilizar tracking.
- Consultas exclusivamente informativas podem utilizar `AsNoTracking()`, quando não houver necessidade de alteração.
- Aplique filtros, ordenação e projeções no banco antes da materialização.
- Evite N+1, `Include()` indiscriminado e carregamento desnecessário de entidades ou coleções.
- Não execute operações concorrentes sobre a mesma instância de `DbContext`.
- Operações assíncronas devem propagar `CancellationToken`.

## 3. Paginação

Toda consulta de listagem deve ser paginada, com tamanho padrão de 10 registros.

Utilize `PagedList<T> : List<T>`, cujo construtor recebe:

```csharp
PagedList(
    IReadOnlyList<T> items,
    int count,
    int pageNumber,
    int pageSize)
```

Regras:
- Validar argumentos: itens não nulos, contagem não negativa, página e tamanho maiores que zero.
- Disponibilizar `TotalCount`, `PageNumber`, `PageSize`, `TotalPages`, `HasPreviousPage` e `HasNextPage`.
- Aplicar filtros e ordenação antes de `Skip()` e `Take()`.
- Garantir ordenação determinística, com critério de desempate.
- Calcular a contagem total considerando os filtros, independentemente da página.
- Executar contagem e recuperação dos registros no banco.
- Não permitir listagens ilimitadas, salvo exceção justificada e aprovada.

## 4. Mapeamento e migrations

- Utilize exclusivamente `IEntityTypeConfiguration<T>` para mapear entidades.
- O `OnModelCreating` deve apenas registrar configurações, preferencialmente com `ApplyConfigurationsFromAssembly()`.
- Configure explicitamente chaves, relacionamentos, nulabilidade, tipos, tamanhos, índices e conversões relevantes.
- Gere migrations com `dotnet ef migrations add <NomeDescritivo>`.
- Revise integralmente o código gerado, verificando alterações destrutivas, nulabilidade, índices, relacionamentos e perda de dados.
- Nunca edite migrations já aplicadas em ambientes compartilhados ou produtivos; crie uma nova migration.
- Alterações de schema, compatibilidade e valores para registros existentes dependem da decisão do usuário.
- Respeite as diretrizes e decisões da `ape-database`.
- Não execute migrations em ambientes compartilhados ou produtivos sem autorização explícita.

## 5. Transações e concorrência

- Respeite os limites transacionais dos agregados e casos de uso, conforme a arquitetura definida.
- Observe a regra de um agregado por transação quando estabelecida pelo projeto.
- Não crie transações desnecessárias nem fragmente operações que exigem atomicidade.
- Utilize concorrência otimista quando definida para o agregado.
- Trate conflitos explicitamente, sem sobrescrever alterações de terceiros.
- Não introduza retries sem avaliar idempotência e consequências de repetição.

## 6. Testes

- Utilize testes de integração com banco real para validar comportamento relacional e específico do provedor.
- Não considere provedores em memória suficientes para comprovar integridade relacional, índices ou comportamento real de migrations.
- Cubra persistência, relacionamentos, unicidade, paginação, tracking, concorrência e migrations, conforme aplicável.
- Utilize Testcontainers conforme a infraestrutura e as convenções do projeto.
- Não substitua testes de integração por mocks quando o objetivo for validar o EF Core ou o provedor real.

## 7. Governança

As convenções são obrigatórias. Qualquer exceção exige justificativa técnica, apresentação dos impactos e aprovação explícita do usuário.

Nunca:
- Transforme preferência técnica em decisão aprovada.
- Invente valores padrão ou estratégias de migração.
- Altere modelagem ou schema contrariando decisões existentes.
- Flexibilize restrições silenciosamente.

## Checklist de revisão

- [ ] DbContext e repositories concretos encapsulados na infraestrutura.
- [ ] DbContext sem propriedades DbSet; acesso via `Set<T>()`.
- [ ] Nenhum vazamento de EF Core ou `IQueryable` para camadas internas.
- [ ] Contratos sem expressões de consulta.
- [ ] Tracking adequado à finalidade da consulta.
- [ ] Paginação padrão de 10, ordenada e determinística.
- [ ] Projeções eficientes e `CancellationToken` propagado.
- [ ] Mapeamentos com `IEntityTypeConfiguration<T>`.
- [ ] Migrations revisadas e aprovadas conforme as decisões do projeto.
- [ ] Transações e concorrência respeitam os agregados.
- [ ] Testes de integração cobrem os comportamentos relevantes.
- [ ] Nenhuma exceção sem aprovação do usuário.

**Princípio fundamental:** a infraestrutura implementa e protege o acesso aos dados sem contaminar o domínio ou os contratos internos com detalhes do Entity Framework Core.
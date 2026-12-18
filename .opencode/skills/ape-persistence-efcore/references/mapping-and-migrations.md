# Mapeamento e Migrations

Esta referência trata de como a entidade vira schema. **Quem decide o schema é a `ape-database`** (tipos, nulabilidade, índices, constraints, defaults, fases de mudança com dados); **quem traduz para o EF Core é esta skill** — `IEntityTypeConfiguration<T>`, geração e revisão da migration. As duas se aplicam juntas em toda mudança de schema, mesmo gerada por ORM.

## Mapeamento: `IEntityTypeConfiguration<T>` exclusivo

- Toda configuração de mapeamento vive numa classe `IEntityTypeConfiguration<T>` por entidade, na infraestrutura (padrão típico: pasta `Persistence/Configurations/`), implementando `Configure(EntityTypeBuilder<T>)`.
- O `OnModelCreating` do `DbContext` **apenas registra** as configurações — preferencialmente uma linha:

```csharp
protected override void OnModelCreating(ModelBuilder modelBuilder) =>
    modelBuilder.ApplyConfigurationsFromAssembly(typeof(VivoraDbContext).Assembly);
```

Nada de Fluent API espalhada no `OnModelCreating`, nada de data annotations de EF na entidade (domínio sem atributo de framework). Se uma configuração não está em `IEntityTypeConfiguration<T>`, ela não existe para esta skill.

### O que configurar explicitamente

Nunca confiar no default silencioso do EF para o que é decisão de schema. Configure, por entidade:

- **Tabela**: `ToTable("...")` com o nome do DER/modelo de dados.
- **Chave**: `HasKey(...)`; `ValueGeneratedNever()` quando a identidade é fornecida pela aplicação ou é a própria FK (PK = FK: a tabela-âncora não gera id próprio — ex.: `patients.id` é o `users.id` correspondente).
- **Colunas**: `HasColumnName(...)`, tipo e tamanho quando relevantes (`HasColumnType`, `HasPrecision`/`HasMaxLength`), nulabilidade (obrigatório vs. `IsRequired(false)` consciente).
- **Defaults de banco**: `HasDefaultValueSql("now()")` para timestamps gerados pelo provedor, `HasDefaultValue(...)` para literais — default de aplicação e default de banco são coisas distintas; registre qual vale.
- **Conversões**: `HasConversion<string>()` para enum persistido como texto (legível e estável a reordenação de enum), conversão para VO primitivo quando o VO é escalar na tabela.
- **Relacionamentos**: `HasOne`/`WithMany`/`WithOne`, `HasForeignKey`, `HasConstraintName("fk_...")` e `OnDelete(...)` **decidido**, nunca o cascade reflexo: cascata só dentro do agregado (parte interna morre com a raiz) ou quando o produto define aquele destino para o dado. Dado clínico/pessoal com destino LGPD pendente não é `Cascade` por omissão — é `Restrict` até a decisão existir.
- **Índices**: `HasIndex(...).IsUnique()` quando a unicidade é regra; nome explícito via `HasDatabaseName("ux_..."/"ix_...")` seguindo a convenção da `ape-database`. Índice só com justificativa (busca/filtro/join real ou unicidade de negócio) — índice também custa escrita. Ajuste de índice para desempenho é decisão conjunta com a `ape-database`, sustentada por consulta real e evidência de medição (ver [performance.md](performance.md)); nunca crie índice "por precaução".
- **Checks**: `HasCheckConstraint("ck_...", "...")` via `ToTable(...)` quando faixa/formato é garantia do banco além da aplicação, decisão da `ape-database`.

### Nomes e convenções

- Tabelas/colunas em `snake_case` (inglês, salvo `idioma_codigo` diverso no config), conforme a convenção da `ape-database` — configure nomes explicitamente (`ToTable`/`HasColumnName`) ou adote a convenção de nomenclatura do provedor no modelo, **uma** das duas, consistentemente no projeto. Misturar default do EF (`PascalCase`) com schema snake_case é defeito.
- PK `id`, FK `<entidade>_id`, índices `ix_<tabela>_<colunas>`, únicos `ux_...`, FKs `fk_<tabela>_<ref>`, checks `ck_<tabela>_<regra>` — os nomes de constraint no mapeamento são os nomes no banco; revisor lê o schema pelo nome.
- Divergência ORM↔banco (precisão de decimal para dinheiro, UTC para timestamps, tamanho de texto) é responsabilidade das duas skills apontarem juntas; nunca aceitar o tipo que "o EF escolheu" sem conferir contra a decisão de schema.

### Objetos de valor e owned types

- VO parte do agregado **sem identidade própria**: prefira serializar na mesma tabela (owned type/primitive collection quando o provedor suporta) — tabela separada para pedaço de VO é decisão de mapeamento, não do modelo, e entra na revisão com a `ape-database`.
- Owned type/complex property é ferramenta de mapeamento: o domínio continua com VO; a configuração traduz. Se o owned type vazar tipo EF para o domínio (atributo, navegação de infra), o desenho está errado.
- Coleção de VOs: tabela própria com FK para a raiz, ou coluna JSON (`HasColumnType("jsonb")` no Postgres) quando a consulta nunca filtra por dentro da coleção — decisão registrada, porque JSON troca indexabilidade e integridade por simplicidade.

## Gerar a migration

```bash
# Com startup project (composition root completa):
dotnet ef migrations add <NomeDescritivo> \
    --project src/Infrastructure \
    --startup-project src/Api

# Com IDesignTimeDbContextFactory na Infrastructure, o startup é dispensável:
dotnet ef migrations add <NomeDescritivo> --project src/Infrastructure

dotnet ef database update --project src/Infrastructure   # aplica no banco de dev
dotnet ef database update <MigrationAnterior> --project src/Infrastructure  # volta (rollback)
```

- Nome descritivo da mudança (`add_phone_to_users`, não `update2`) — uma migration = uma mudança coesa.
- A migration nasce do diff modelo↔snapshot: se o mapeamento mudou e a migration não reflete, o snapshot está errado — regenere, nunca edite o snapshot à mão. Conflito de merge no snapshot se resolve regenerando a partir do modelo compilado, não editando linhas à força.

## Revisar a migration gerada — obrigatório, integralmente

Gerar não é aceitar. Leia o `Up` e o `Down` gerados conferindo:

- **Destruição silenciosa**: renomeação de coluna/tabela aparece como `DROP` + `ADD` (perda de dados) — reescreva como rename manual no migration gerado (ainda não aplicado, pode editar) ou divida em fases; `DROP TABLE`/`DROP COLUMN` de dado que a feature não mandou destruir é bloqueante.
- **Nulabilidade e defaults**: coluna nova `NOT NULL` em tabela com dados exige default/backfill decidido com o usuário; sem isso a migration quebra em dev populado e em produção.
- **Índices e constraints**: nomes conferem com a convenção; único novo pode falhar sobre dados duplicados existentes — aponte antes de aplicar.
- **Relacionamentos**: FK e `OnDelete` conferem com a decisão; cascata nova sobre dado que não devia morrer junto é bloqueante.
- **Down**: reverte de verdade? Mudança irreversível (drop de coluna com dados) deve ser dita explicitamente ao usuário antes de aceitar, e o rollback testado quando o banco suportar.

## Aplicar e evoluir

- Migration **aplicada em ambiente compartilhado/produtivo é imutável**: errou, crie nova migration corrigindo. Edição silenciosa diverge ambientes e quebra checksum/histórico. (Migration recém-gerada, ainda não aplicada em nenhum ambiente compartilhado, pode ser ajustada à mão — é o caso do rename acima.)
- Nunca execute migration em ambiente compartilhado/produtivo sem autorização explícita do usuário; em dev local, aplique e teste o rollback.
- Mudança perigosa em tabela populada (renomear/remover coluna, mudar tipo, `NOT NULL` novo): fases **expand → migrate → contract** da `ape-database` — o EF gera cada fase como migration própria, e o backfill entre elas é decisão registrada, não chute desta skill.
- Alterações de schema, compatibilidade e valores para registros existentes dependem da decisão do usuário: qual o valor das linhas existentes (default fixo, backfill calculado) é pergunta antes da migration, nunca default inventado pelo agente.
- Para revisão fora da máquina ou pipeline, `dotnet ef migrations script <de> <para>` gera o SQL incremental — útil para a `ape-database` conferir o que o ORM vai rodar; o script revisado é o mesmo `Up` da migration.

## Checklist de mapeamento e migrations

- [ ] Toda configuração em `IEntityTypeConfiguration<T>`; `OnModelCreating` só registra (`ApplyConfigurationsFromAssembly`).
- [ ] Chaves, colunas, tipos, nulabilidade, defaults, conversões, índices e checks explícitos; nomes conforme a convenção da `ape-database`.
- [ ] `OnDelete` decidido por relacionamento — nenhum cascade por reflexo/domínio errado.
- [ ] Migration gerada e **revisada integralmente** (Up/Down, destrutivos, dados existentes) antes de aplicar.
- [ ] Aplicada em dev e rollback testado quando suportado; nenhuma migration aplicada editada.
- [ ] Decisões de schema (default/backfill/fases) da `ape-database`/usuário registradas — nenhuma inventada.

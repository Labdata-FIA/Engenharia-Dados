# Gabarito: Lab Clickstream + Lakehouse (uso do professor)

> Material para o professor. Sugestão: libere o gabarito de um desafio **só para o grupo que travar por mais de 10-15 minutos**.
> O gabarito do **Desafio 2** é pré-requisito da Parte 3 (a `dim_produto` depende dele).

---

<!-- gabarito:1 -->
## Desafio 1: Problemas de qualidade na Bronze

| # | Tabela.coluna | Problema | Tratamento na Silver |
|---|---|---|---|
| 1 | `clientes.id_cliente` | ~4% dos clientes aparecem 2 vezes (versões diferentes, `atualizado_em` diferente) | `ORDER BY atualizado_em DESC LIMIT 1 BY id` |
| 2 | `clientes.uf` | minúsculas e espaços (`' SP'`, `'rj'`, `'MG '`) | `upper(trim(uf))` |
| 3 | `clientes.email` | maiúsculas e nulos | `lower(trim(email))`, mantém nulo |
| 4 | `clientes.dt_cadastro` | dois formatos: `AAAA-MM-DD` e `DD/MM/AAAA` | `parseDateTimeBestEffort` |
| 5 | `produtos.id_produto` | produtos com 2 versões (reajuste de preço) | mais recente por `atualizado_em` |
| 6 | `produtos.preco` | texto, ~20% no formato brasileiro `1.299,90` | troca `.`→'' e `,`→`.` quando tem vírgula |
| 7 | `produtos.ativo` | `S`, `N`, `sim`, `true`, `1` | normaliza para `UInt8` |
| 8 | `produtos.categoria` | maiúsculas e espaços (`' Casa'`, `'MODA'`) | `initcapUTF8(lowerUTF8(trim()))` |
| 9 | `eventos.event_id` | ~1% duplicados (reenvio do app) | `LIMIT 1 BY event_id` |
| 10 | `eventos.event_type` | ~3% em maiúsculas (`PAGE_VIEW`) | `lower(trim())` |
| 11 | `eventos.user_agent` | ~2% das sessões são **bots** (Googlebot, bingbot, AhrefsBot...) | filtro `NOT ILIKE '%bot%'` |
| 12 | `eventos.ts` | epoch em **milissegundos**, UTC | `fromUnixTimestamp64Milli(ts, 'America/Sao_Paulo')` |
| 13 | `eventos.preco` | `Float64`: o CAST direto para Decimal **trunca** (0.29 → 0.28) | converter via `toString` |
| - | `eventos.id_cliente` / `id_produto` nulos | **não é erro**: visitante anônimo / página sem produto | membro desconhecido `0` |

Consultas de apoio:

```sql
SELECT count() AS linhas, uniqExact(id_cliente) AS clientes FROM bronze.clientes;
SELECT uf, count() FROM bronze.clientes GROUP BY uf ORDER BY uf;
SELECT countIf(email IS NULL) AS nulos, countIf(email != lower(email)) AS maiusculos FROM bronze.clientes;
SELECT countIf(match(dt_cadastro, '^\\d{2}/\\d{2}/\\d{4}$')) AS formato_br, count() FROM bronze.clientes;
SELECT count(), uniqExact(id_produto) FROM bronze.produtos;
SELECT preco FROM bronze.produtos WHERE preco LIKE '%,%' LIMIT 5;
SELECT ativo, count() FROM bronze.produtos GROUP BY ativo;
SELECT categoria, count() FROM bronze.produtos GROUP BY categoria ORDER BY categoria;
SELECT count() AS linhas, uniqExact(event_id) AS distintos FROM bronze.eventos;
SELECT event_type, count() FROM bronze.eventos GROUP BY event_type ORDER BY event_type;
SELECT topK(10)(user_agent) FROM bronze.eventos;
```
<!-- /gabarito:1 -->

---

<!-- gabarito:2 -->
## Desafio 2: Silver de produtos

```sql
INSERT INTO FUNCTION s3(
    'http://minio:9000/lakehouse/silver/produtos/produtos.parquet',
    'cursolab', 'cursolab', 'Parquet')
SELECT
    id_produto                                         AS produto_id,
    trim(nome)                                         AS nome,
    initcapUTF8(lowerUTF8(trim(categoria)))            AS categoria,
    trim(marca)                                        AS marca,
    CAST(
        if(position(preco, ',') > 0,
           replaceAll(replaceAll(preco, '.', ''), ',', '.'),   -- "1.299,90" -> "1299.90"
           preco)
        AS Decimal(10, 2))                             AS preco,
    toUInt8(lower(trim(ativo)) IN ('s', 'sim', 'true', '1')) AS ativo,
    parseDateTime(atualizado_em, '%Y-%m-%d %H:%i:%s')  AS atualizado_em
FROM bronze.produtos
ORDER BY produto_id, atualizado_em DESC
LIMIT 1 BY produto_id
SETTINGS s3_truncate_on_insert = 1;

CREATE TABLE silver.produtos
ENGINE = S3('http://minio:9000/lakehouse/silver/produtos/*.parquet', 'cursolab', 'cursolab', 'Parquet');
```

Resultado esperado da validação: `500 | 500`, **6 categorias**, preços entre ~20 e ~9.000.
<!-- /gabarito:2 -->

---

<!-- gabarito:3 -->
## Desafio 3: Perguntas de modelagem

1. **Grão:** `fato_eventos` = **um evento de navegação** (uma interação de uma sessão). `fato_vendas` = **um item de um pedido** (produto × pedido).
2. **Membro desconhecido:** com FK nula, o `INNER JOIN` **descarta** a linha e a receita "some" do relatório. Com id `0` → "Visitante anônimo", toda linha da fato encontra par na dimensão, os totais batem e o relatório mostra explicitamente quanto vem de anônimos. No ClickHouse ainda há um ganho de performance: colunas não-`Nullable` são mais leves.
3. **ORDER BY `(event_type, toDate(event_ts), produto_id)`** favorece consultas que filtram por **tipo de evento** e **período** (ex.: "compras da última semana"), que são as do dashboard, e depois por produto. "Tudo do cliente X" faria **full scan**, porque `cliente_id` não está na chave. Alternativas: uma **projection** com outra ordenação, um **skip index** (`bloom_filter`) em `cliente_id`, ou uma tabela/MV ordenada por cliente.
4. **Dimensões** recebem **atualizações** (o cliente muda de segmento) e precisamos de uma versão por chave: a `ReplacingMergeTree(atualizado_em)` mantém a mais recente. **Fatos** são **imutáveis** (um evento aconteceu e pronto): não há o que substituir, e a `MergeTree` pura é mais simples e rápida.
<!-- /gabarito:3 -->

---

<!-- gabarito:4 -->
## Desafio 4: fato_vendas

```sql
CREATE TABLE gold.fato_vendas
(
    pedido_id       String,
    venda_ts        DateTime64(3, 'America/Sao_Paulo'),
    data_id         UInt32,
    cliente_id      UInt32,
    produto_id      UInt32,
    dispositivo     LowCardinality(String),
    canal           LowCardinality(String),
    quantidade      UInt16,
    preco_unitario  Decimal(10, 2),
    valor_total     Decimal(12, 2),
    ingestao_ts     DateTime DEFAULT now()     -- coluna técnica: ajuda em backfills (Desafio 6)
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(venda_ts)
ORDER BY (toDate(venda_ts), produto_id, cliente_id);

CREATE MATERIALIZED VIEW gold.mv_fato_vendas TO gold.fato_vendas AS
SELECT
    pedido_id,
    event_ts                AS venda_ts,
    toYYYYMMDD(event_ts)    AS data_id,
    cliente_id,
    produto_id,
    dispositivo,
    canal,
    quantidade,
    preco_unitario,
    valor_total
FROM gold.fato_eventos
WHERE event_type = 'purchase';

-- Backfill (o streaming ainda não começou, então tudo que está na fato é histórico)
INSERT INTO gold.fato_vendas
    (pedido_id, venda_ts, data_id, cliente_id, produto_id, dispositivo, canal,
     quantidade, preco_unitario, valor_total)
SELECT
    pedido_id, event_ts, toYYYYMMDD(event_ts), cliente_id, produto_id, dispositivo, canal,
    quantidade, preco_unitario, valor_total
FROM gold.fato_eventos
WHERE event_type = 'purchase';

-- Validação
SELECT
    (SELECT sum(valor_total) FROM gold.fato_vendas)                                  AS receita_vendas,
    (SELECT sum(valor_total) FROM gold.fato_eventos WHERE event_type = 'purchase')   AS receita_eventos,
    receita_vendas = receita_eventos                                                 AS bate;
```

**Justificativa:** `MergeTree`, porque venda é fato imutável. O `ORDER BY` começa por **data**, já que quase toda análise de vendas filtra período, e segue por produto e cliente para as quebras mais comuns.

> Se o grupo fizer o desafio **depois** de ligar o streaming, o backfill precisa de `WHERE origem = 'batch'` para não duplicar o que a MV já gravou.
<!-- /gabarito:4 -->

---

<!-- gabarito:5 -->
## Desafio 5: Duplicatas no streaming

```sql
SELECT
    count()                       AS eventos,
    uniqExact(event_id)           AS distintos,
    eventos - distintos           AS duplicados
FROM gold.fato_eventos
WHERE origem = 'stream';
```

**Por que `LIMIT 1 BY` não funciona na MV:** a MV é um *trigger de INSERT*. Ela enxerga **apenas o bloco de mensagens que está sendo inserido agora** (algumas centenas ou milhares de linhas), não a tabela de destino. Se a cópia chega em outro bloco, a MV não tem como saber que o evento já existe.

**Alternativas:**

| Abordagem | Como | Custo |
|---|---|---|
| `ReplacingMergeTree` | fato com `ORDER BY (..., event_id)`: o merge elimina repetidos | deduplicação **eventual**: até o merge, consultas precisam de `FINAL` (mais lento). E os agregados alimentados pela MV **já contaram em dobro** |
| Deduplicar na leitura | views com `LIMIT 1 BY event_id` ou métricas com `uniqExact` | custo em **toda** consulta |
| `OPTIMIZE TABLE ... DEDUPLICATE BY event_id` periódico | job agendado | pesado (reescreve partes); não corrige agregados |
| Resolver na origem | producer idempotente / transações Kafka + chave única | depende do time do app; não cobre reenvio feito pelo próprio app |

Ponto-chave para discussão: **no mundo real a entrega é "pelo menos uma vez"**. O desenho precisa tolerar duplicatas ou removê-las antes dos agregados.
<!-- /gabarito:5 -->

---

<!-- gabarito:6 -->
## Desafio 6: agg_vendas_hora_uf

**Design:** ler da **`fato_vendas`**: ela já está filtrada (só `purchase`), tem o grão certo (item de pedido) e é bem menor. A MV dispara só quando entra venda.

```sql
CREATE TABLE gold.agg_vendas_hora_uf
(
    hora     DateTime('America/Sao_Paulo'),
    uf       LowCardinality(String),
    canal    LowCardinality(String),
    receita  AggregateFunction(sum, Decimal(12, 2)),
    pedidos  AggregateFunction(uniqExact, String),
    itens    AggregateFunction(sum, UInt16)
)
ENGINE = AggregatingMergeTree
PARTITION BY toYYYYMM(hora)
ORDER BY (hora, uf, canal);

CREATE MATERIALIZED VIEW gold.mv_agg_vendas_hora_uf TO gold.agg_vendas_hora_uf AS
SELECT
    toStartOfHour(venda_ts)                          AS hora,
    dictGet('gold.dict_cliente', 'uf', cliente_id)   AS uf,
    canal,
    sumState(valor_total)                            AS receita,
    uniqExactState(pedido_id)                        AS pedidos,
    sumState(quantidade)                             AS itens
FROM gold.fato_vendas
GROUP BY hora, uf, canal;

-- Backfill: só o que entrou ANTES da MV existir.
-- A hora de criação da MV está em system.tables.
INSERT INTO gold.agg_vendas_hora_uf
SELECT
    toStartOfHour(venda_ts)                          AS hora,
    dictGet('gold.dict_cliente', 'uf', cliente_id)   AS uf,
    canal,
    sumState(valor_total),
    uniqExactState(pedido_id),
    sumState(quantidade)
FROM gold.fato_vendas
WHERE ingestao_ts < (SELECT metadata_modification_time
                     FROM system.tables
                     WHERE database = 'gold' AND name = 'mv_agg_vendas_hora_uf')
GROUP BY hora, uf, canal;

-- Top 5 UFs no canal pago, últimas 24h
SELECT
    uf,
    sumMerge(receita)        AS receita,
    uniqExactMerge(pedidos)  AS pedidos,
    sumMerge(itens)          AS itens
FROM gold.agg_vendas_hora_uf
WHERE canal = 'pago'
  AND hora >= now() - INTERVAL 24 HOUR
GROUP BY uf
ORDER BY receita DESC
LIMIT 5;
```

> 💡 `N/A` deve aparecer no topo: são compras de **visitantes anônimos** (*guest checkout*, ~30% das sessões). É uma boa provocação: "o marketing sabe que quase um terço da receita não tem UF?" Para ranquear só clientes identificados, use `AND uf != 'N/A'`.

> `ingestao_ts` tem resolução de segundos, então linhas gravadas **no mesmo segundo** da criação da MV podem ser contadas em dobro ou perdidas. Para o lab é aceitável. Em produção, o padrão é pausar a ingestão (`DETACH` da tabela Kafka) durante a troca, ou fazer o backfill por partições fechadas.
>
> Se o grupo não criou `ingestao_ts` na `fato_vendas`, o backfill pode ler da `fato_eventos` (que tem `ingestao_ts`) com `event_type = 'purchase'`.
<!-- /gabarito:6 -->

---

<!-- gabarito:7 -->
## Desafio 7: Funil por dispositivo

```sql
SELECT
    dispositivo,
    countIf(nivel >= 1)  AS viu_produto,
    countIf(nivel >= 2)  AS carrinho,
    countIf(nivel >= 3)  AS checkout,
    countIf(nivel >= 4)  AS compra,
    round(100 * carrinho / viu_produto, 1)  AS pct_carrinho,
    round(100 * checkout / carrinho, 1)     AS pct_checkout,
    round(100 * compra / checkout, 1)       AS pct_compra,
    round(100 * compra / viu_produto, 2)    AS conversao_total
FROM
(
    SELECT
        session_id,
        any(dispositivo) AS dispositivo,
        windowFunnel(3600)(
            toDateTime(event_ts),
            event_type = 'page_view' AND produto_id > 0,
            event_type = 'add_to_cart',
            event_type = 'checkout',
            event_type = 'purchase'
        ) AS nivel
    FROM gold.fato_eventos
    WHERE event_ts >= now() - INTERVAL 7 DAY
    GROUP BY session_id
)
GROUP BY dispositivo
ORDER BY conversao_total DESC;
```

**Resultado esperado:** o **desktop** converte bem mais que o mobile (o gerador usa fator 1,3 contra 0,8). O mobile perde mais gente nas etapas **ver produto → carrinho** e **carrinho → checkout**. Da etapa checkout para compra, todos ficam em ~70%.
<!-- /gabarito:7 -->

---

<!-- gabarito:8 -->
## Desafio 8: Produtos que "não existem"

```sql
-- 1. Eventos de lançamentos na fato (o produto_id está correto)
SELECT produto_id, count() AS eventos, sum(valor_total) AS receita
FROM gold.fato_eventos
WHERE produto_id > 9000
GROUP BY produto_id
ORDER BY produto_id;

-- ... mas no agregado a categoria ficou VAZIA
SELECT categoria, countMerge(eventos) AS eventos, sumMerge(receita) AS receita
FROM gold.agg_eventos_hora
WHERE categoria = ''
GROUP BY categoria;
```

1. A categoria aparece como **`''`** (string vazia): é o valor *default* que o `dictGet` devolve quando a chave não existe no dicionário.
2. Depois do INSERT na `dim_produto` e do reload do dicionário, os eventos **novos** entram com `Eletrônicos`.
3. Os eventos **antigos** continuam com `''` no agregado: a MV executou o `dictGet` **no momento do INSERT** e **gravou o resultado**. O agregado "congelou" o atributo da dimensão. Já a `fato_eventos` está correta, porque guarda só o `produto_id`, e qualquer JOIN ou `dictGet` feito **na consulta** já mostra a categoria certa.
4. **Lições e desenhos alternativos:**
   * Guardar no agregado a **chave** (`produto_id`) em vez do **atributo** (`categoria`) e resolver a categoria com `dictGet` **na consulta**. Os dicionários são rápidos o suficiente para isso.
   * Se o atributo precisar ficar no agregado, ter um processo de **reconstrução** (`TRUNCATE` + backfill, ou uma *refreshable materialized view*).
   * Sinalizar órfãos explicitamente: `dictGetOrDefault(..., 'Não cadastrado')` ou `DEFAULT 'Não cadastrado'` no atributo do dicionário.
   * Às vezes congelar **é o desejado**: "categoria **no momento da venda**" é um comportamento tipo SCD-2. O importante é que seja uma **decisão consciente**.
<!-- /gabarito:8 -->

---

## Sugestões para a discussão final

1. **ClickHouse × Spark no lake:** o ClickHouse é ótimo para transformações SQL de volume moderado e baixa latência, sem cluster separado. Spark/dbt ganham em pipelines complexos, joins muito grandes, formatos de tabela transacionais (Iceberg/Delta com `MERGE`), orquestração e linhagem.
2. **Replay do streaming:** falta a **Bronze do stream**. Opções: retenção longa no Kafka, **Kafka Connect S3 Sink** gravando o tópico em `bronze/eventos_stream/`, ou uma MV extra gravando numa tabela engine `S3`. Com isso, um bug na MV se corrige reprocessando a partir da Bronze.
3. **Regra duplicada:** risco de as duas versões divergirem com o tempo. Mitigações: funções SQL definidas pelo usuário (`CREATE FUNCTION`), um único pipeline (stream para a Bronze e batch a partir dela, a "arquitetura Kappa"), ou dbt gerando os dois SQLs a partir de uma macro.
4. **JOIN × dicionário × OBT:** JOIN para análises ad hoc com dimensões grandes; dicionário para dimensões pequenas e médias acessadas a toda hora (dashboards); OBT quando o consumidor não sabe ou não pode fazer JOIN (ferramentas de BI, Data Science), aceitando a redundância.
5. **SCD-2:** dimensão com `valido_de` / `valido_ate` e chave substituta (*surrogate key*). A fato passa a guardar a **chave da versão**, ou usa-se `ASOF JOIN` por data. Dicionários do tipo `RANGE_HASHED` resolvem "atributo vigente na data X".

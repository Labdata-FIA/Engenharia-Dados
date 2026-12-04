# Lab ClickHouse: Clickstream em tempo real + Lakehouse Medalhão

## Disclaimer
> **As configurações dos Laboratórios é puramente para fins de desenvolvimento local e estudos**

---

## O cenário

A **FIA Shop** é um e-commerce que quer responder, **em tempo real**, perguntas como:

* Quanto estamos vendendo **agora**, por categoria?
* Em qual etapa do **funil** (ver produto → carrinho → checkout → compra) perdemos mais clientes? Isso muda entre mobile e desktop?
* Qual região e qual canal de marketing trazem mais receita?

Hoje os dados estão espalhados: os **cadastros** (clientes e produtos) saem do ERP em arquivos, o **histórico de navegação** está em arquivos JSON e os **eventos novos** chegam pelo **Kafka**.

Sua missão é montar a plataforma analítica completa:

1. Um **Lakehouse no MinIO** com arquitetura **medalhão** (Bronze → Silver → Gold).
2. Um **modelo dimensional (estrela)** no ClickHouse, com **fatos** e **dimensões**.
3. Uma **ingestão em streaming** Kafka → ClickHouse, sem nenhuma ferramenta além do próprio ClickHouse.
4. **Agregações em tempo real** com `AggregatingMergeTree` para um dashboard que responde em milissegundos.

---

## Arquitetura

```mermaid
flowchart LR
    subgraph Origem
        ERP[(ERP<br/>clientes / produtos)]
        SITE[Site FIA Shop<br/>clickstream]
    end

    subgraph MinIO["MinIO - Lakehouse (bucket lakehouse)"]
        B[🥉 Bronze<br/>JSON bruto]
        S[🥈 Silver<br/>Parquet limpo]
        G[🥇 Gold<br/>Parquet - marts]
    end

    subgraph ClickHouse
        DIM[dim_cliente<br/>dim_produto<br/>dim_data]
        FATO[fato_eventos<br/>fato_vendas]
        AGG[agg_eventos_hora<br/>AggregatingMergeTree]
        KAFKA_T[kafka_eventos<br/>Kafka Engine]
    end

    ERP -- notebook 01 --> B
    SITE -- histórico<br/>notebook 01 --> B
    B -- INSERT INTO FUNCTION s3 --> S
    S --> DIM
    S --> FATO
    SITE -- notebook 02 --> K[[Kafka<br/>clickstream.eventos]]
    K --> KAFKA_T -- Materialized View --> FATO
    FATO -- Materialized View --> AGG
    FATO -- export --> G
```

| Camada | Onde fica | O que tem | Quem escreve |
|---|---|---|---|
| 🥉 **Bronze** | MinIO `lakehouse/bronze/` | Dado **cru**, exatamente como a origem mandou (JSON) | Notebook Python |
| 🥈 **Silver** | MinIO `lakehouse/silver/` | Dado **limpo, tipado e sem duplicatas** (Parquet) | ClickHouse (`INSERT INTO FUNCTION s3`) |
| 🥇 **Gold** | ClickHouse + MinIO `lakehouse/gold/` | **Modelo dimensional** e **agregados** prontos para consumo | ClickHouse |

> 💡 **Por que o ClickHouse no meio de um Lakehouse?** O ClickHouse consegue **ler e escrever direto no S3/MinIO** (Parquet, JSON, CSV...), então ele funciona como **motor de transformação** do lake (como o Spark faria) **e** como **camada de serving** de baixa latência para a Gold.

---

## Modelo dimensional (Gold)

```mermaid
erDiagram
    dim_data     ||--o{ fato_eventos : "data_id"
    dim_cliente  ||--o{ fato_eventos : "cliente_id"
    dim_produto  ||--o{ fato_eventos : "produto_id"
    dim_data     ||--o{ fato_vendas  : "data_id"
    dim_cliente  ||--o{ fato_vendas  : "cliente_id"
    dim_produto  ||--o{ fato_vendas  : "produto_id"

    fato_eventos {
        UUID event_id
        DateTime64 event_ts
        UInt32 data_id FK
        UInt32 cliente_id FK
        UInt32 produto_id FK
        String session_id
        String event_type
        String dispositivo
        String canal
        Decimal valor_total
    }
    fato_vendas {
        String pedido_id
        UInt32 data_id FK
        UInt32 cliente_id FK
        UInt32 produto_id FK
        UInt16 quantidade
        Decimal valor_total
    }
    dim_cliente {
        UInt32 cliente_id PK
        String cidade
        String uf
        String regiao
        String segmento
    }
    dim_produto {
        UInt32 produto_id PK
        String nome
        String categoria
        String marca
        String faixa_preco
    }
    dim_data {
        UInt32 data_id PK
        Date data
        String nome_mes
        String nome_dia_semana
        UInt8 fim_de_semana
    }
```

---


---

# Parte 0 - Preparando o ambiente 

### 🛠️ 0.1 Subindo os containers

```sh
docker compose up -d zookeeper kafka-broker minio clickhouse jupyter-clickstream
```

| Serviço | URL | Usuário / senha |
|---|---|---|
| MinIO (console) | http://localhost:9001 | `admin` / `minioadmin` |
| Jupyter Lab | http://localhost:8891 | sem senha |

> Pode usar o **DBeaver** (como na aula 25) 

### 🛠️ 0.2 Access Key do MinIO

O ClickHouse acessa o MinIO com a access key `cursolab` / `cursolab` (a mesma da aula **25.Olap**).
Se você ainda não criou, crie pelo console do MinIO (**Access Keys → Create access key**).


### 🛠️ 0.3 Criando os bancos no ClickHouse

Cada camada do medalhão ganha um banco no ClickHouse:

```sql
CREATE DATABASE IF NOT EXISTS bronze;   -- tabelas que APONTAM para o MinIO (dado cru)
CREATE DATABASE IF NOT EXISTS silver;   -- tabelas que APONTAM para o MinIO (Parquet limpo)
CREATE DATABASE IF NOT EXISTS gold;     -- tabelas MergeTree (modelo estrela + agregados)
```

> 💡 Nos bancos `bronze` e `silver` o ClickHouse **não guarda nenhum dado**: as tabelas usam a engine `S3` e só apontam para arquivos do MinIO.
> Já no banco `gold`, o dado fica **dentro do ClickHouse**, otimizado para consultas.

---

# Parte 1 - 🥉 Bronze 

### 🛠️ 1.1 Ingestão batch

Abra o Jupyter (http://localhost:8891) e execute o notebook **`01-ingestao-bronze.ipynb`** do início ao fim.

Ele grava no bucket `lakehouse`:

```text
lakehouse/
└── bronze/
    ├── cadastro/
    │   ├── clientes/clientes_AAAAMMDD.json
    │   └── produtos/produtos_AAAAMMDD.json
    └── eventos/
        ├── dt=2026-11-03/eventos_20261103.json.gz
        ├── dt=2026-11-04/eventos_20261104.json.gz
        └── ... (30 dias)
```

### 🛠️ 1.2 Consultando o lake **sem carregar nada**

A table function `s3()` lê os arquivos direto do MinIO. Repare no **glob** (`*`), que lê todas as pastas de uma vez, e no `.gz`, que é descompactado automaticamente:

```sql
SELECT *
FROM s3('http://minio:9000/lakehouse/bronze/eventos/*/*.json.gz', 'cursolab', 'cursolab', 'JSONEachRow')
LIMIT 10;
```

O ClickHouse **infere o schema** sozinho:

```sql
DESCRIBE s3('http://minio:9000/lakehouse/bronze/eventos/*/*.json.gz', 'cursolab', 'cursolab', 'JSONEachRow');
```

Partições no estilo **Hive** (`dt=...`) viram uma coluna. Compare quantas linhas cada consulta precisou **ler**:

```sql
-- Lê TODOS os arquivos
SELECT count()
FROM s3('http://minio:9000/lakehouse/bronze/eventos/*/*.json.gz', 'cursolab', 'cursolab', 'JSONEachRow');

-- Lê só a pasta de UM dia (partition pruning)
SELECT dt, count()
FROM s3('http://minio:9000/lakehouse/bronze/eventos/*/*.json.gz', 'cursolab', 'cursolab', 'JSONEachRow')
WHERE dt = toString(today() - 1)
GROUP BY dt
SETTINGS use_hive_partitioning = 1;
```

```sql
SYSTEM FLUSH LOGS;

SELECT
    event_time,
    formatReadableQuantity(read_rows) AS linhas_lidas,
    query_duration_ms,
    substring(query, 1, 60) AS consulta
FROM system.query_log
WHERE type = 'QueryFinish'
  AND query ILIKE '%count()%lakehouse/bronze/eventos%'
  AND query NOT ILIKE '%query_log%'
ORDER BY event_time DESC
LIMIT 2;
```

### 🛠️ 1.3 Tabelas da Bronze

Para não repetir a URL toda hora, criamos **tabelas S3** com o schema **explícito**: na Bronze não confiamos em inferência. Repare que **tudo que pode vir sujo** é declarado como `String`.

```sql
CREATE TABLE bronze.clientes
(
    id_cliente    UInt32,
    nome          String,
    email         Nullable(String),
    cidade        String,
    uf            String,
    dt_cadastro   String,
    segmento      String,
    atualizado_em String
)
ENGINE = S3('http://minio:9000/lakehouse/bronze/cadastro/clientes/*.json', 'cursolab', 'cursolab', 'JSONEachRow');

CREATE TABLE bronze.produtos
(
    id_produto    UInt32,
    nome          String,
    categoria     String,
    marca         String,
    preco         String,
    ativo         String,
    atualizado_em String
)
ENGINE = S3('http://minio:9000/lakehouse/bronze/cadastro/produtos/*.json', 'cursolab', 'cursolab', 'JSONEachRow');

CREATE TABLE bronze.eventos
(
    event_id    String,
    ts          Int64,
    session_id  String,
    id_cliente  Nullable(UInt32),
    id_produto  Nullable(UInt32),
    event_type  String,
    device      String,
    utm_source  String,
    qtd         Nullable(UInt16),
    preco       Nullable(Float64),
    pedido_id   Nullable(String),
    user_agent  String
)
ENGINE = S3('http://minio:9000/lakehouse/bronze/eventos/*/*.json.gz', 'cursolab', 'cursolab', 'JSONEachRow');
```

```sql
SELECT * FROM bronze.clientes LIMIT 5;
SELECT * FROM bronze.produtos LIMIT 5;
SELECT _path, * FROM bronze.eventos LIMIT 5;
```

> `_path`, `_file` e `_size` são **colunas virtuais**: o ClickHouse informa de qual arquivo veio cada linha. Isso é ótimo para auditoria e linhagem.

<!-- desafio:1 -->
## 🧠 Desafio 1: Perfil de qualidade da Bronze 

Antes de limpar, é preciso **saber o que está sujo**. Usando **apenas SQL** sobre `bronze.clientes`, `bronze.produtos` e `bronze.eventos`, encontre **pelo menos 6 problemas de qualidade** e anote, para cada um:

| # | Tabela.coluna | Problema encontrado | Consulta que prova | Como tratar na Silver |
|---|---|---|---|---|
| 1 | | | | |

Funções que ajudam: `count()`, `uniqExact()`, `countIf()`, `groupArray()`, `topK(10)(coluna)`, `match(coluna, 'regex')`, `length()`, `isNull()`.

<details><summary>💡 Dica 1: onde procurar</summary>

* A quantidade de **linhas** bate com a quantidade de **chaves**?
* Os campos de **texto categórico** (UF, categoria, tipo de evento) têm só os valores esperados?
* As **datas** e os **preços** estão todos no mesmo formato?
* Quem está navegando no site é sempre **gente**?
</details>

<details><summary>💡 Dica 2: uma consulta para começar</summary>

```sql
SELECT count() AS linhas, uniqExact(id_cliente) AS clientes_distintos
FROM bronze.clientes;
```
</details>

> 💬 Nem todo `NULL` é erro! `id_cliente` nulo num evento significa **visitante não logado**. Discuta com o grupo: como representar isso na Gold?

---

# Parte 2 - 🥈 Silver 

Regras da Silver:
* **Tipos corretos** (datas são datas, dinheiro é `Decimal`).
* **Nomes padronizados** em português (`id_cliente` → `cliente_id`).
* **Sem duplicatas** e **sem lixo** (bots, por exemplo).
* Formato **Parquet** (colunar, comprimido e com schema embutido).

Quem faz a transformação é o próprio ClickHouse: ele **lê** a Bronze no MinIO e **escreve** a Silver no MinIO com `INSERT INTO FUNCTION s3(...)`.

### 🛠️ 2.1 Silver de clientes

Primeiro, **teste** a transformação com um `SELECT` (sempre faça isso antes de gravar!):

```sql
SELECT
    id_cliente                                   AS cliente_id,
    trim(nome)                                   AS nome,
    lower(trim(email))                           AS email,
    cidade,
    upper(trim(uf))                              AS uf,
    toDate(parseDateTimeBestEffort(dt_cadastro)) AS dt_cadastro,
    segmento,
    parseDateTime(atualizado_em, '%Y-%m-%d %H:%i:%s') AS atualizado_em
FROM bronze.clientes
ORDER BY cliente_id, atualizado_em DESC
LIMIT 1 BY cliente_id          -- fica só a versão MAIS RECENTE de cada cliente
LIMIT 10;
```

> 💡 `LIMIT 1 BY coluna` é um recurso do ClickHouse: devolve **N linhas por valor** da coluna. Combinado com o `ORDER BY ... DESC`, fica só o registro mais recente de cada cliente, sem precisar de `ROW_NUMBER()`.

Agora grave no lake:

```sql
INSERT INTO FUNCTION s3(
    'http://minio:9000/lakehouse/silver/clientes/clientes.parquet',
    'cursolab', 'cursolab', 'Parquet')
SELECT
    id_cliente                                   AS cliente_id,
    trim(nome)                                   AS nome,
    lower(trim(email))                           AS email,
    cidade,
    upper(trim(uf))                              AS uf,
    toDate(parseDateTimeBestEffort(dt_cadastro)) AS dt_cadastro,
    segmento,
    parseDateTime(atualizado_em, '%Y-%m-%d %H:%i:%s') AS atualizado_em
FROM bronze.clientes
ORDER BY cliente_id, atualizado_em DESC
LIMIT 1 BY cliente_id
SETTINGS s3_truncate_on_insert = 1;   -- sobrescreve o arquivo se rodar de novo (idempotência)
```

### 🛠️ 2.2 Silver de eventos (particionada por dia)

Os eventos vão para uma pasta por dia (`dt=AAAA-MM-DD`), usando o **horário de São Paulo**.

> ⚠️ **Pegadinha:** `CAST(0.29 AS Decimal(10,2))` resulta em `0.28`! A conversão de `Float` para `Decimal` **trunca** o erro de ponto flutuante. Rode `SELECT CAST(0.29 AS Decimal(10,2)), CAST(toString(0.29) AS Decimal(10,2))` e confira. Por isso convertemos **via string**.

```sql
INSERT INTO FUNCTION s3(
    'http://minio:9000/lakehouse/silver/eventos/dt={_partition_id}/eventos.parquet',
    'cursolab', 'cursolab', 'Parquet')
PARTITION BY toDate(event_ts)
SELECT
    event_id,
    fromUnixTimestamp64Milli(ts, 'America/Sao_Paulo')     AS event_ts,
    session_id,
    ifNull(id_cliente, 0)                                 AS cliente_id,   -- 0 = visitante anônimo
    ifNull(id_produto, 0)                                 AS produto_id,   -- 0 = página sem produto
    ifNull(pedido_id, '')                                 AS pedido_id,
    lower(trim(event_type))                               AS event_type,
    device                                                AS dispositivo,
    utm_source                                            AS canal,
    ifNull(qtd, 0)                                        AS quantidade,
    CAST(toString(ifNull(preco, 0)) AS Decimal(10, 2))    AS preco_unitario,
    CAST(quantidade * preco_unitario AS Decimal(12, 2))   AS valor_total
FROM bronze.eventos
WHERE user_agent NOT ILIKE '%bot%'      -- remove tráfego de robôs
ORDER BY event_ts
LIMIT 1 BY event_id                     -- remove eventos reenviados
SETTINGS s3_truncate_on_insert = 1;
```

Abra o console do MinIO e veja as pastas criadas em `lakehouse/silver/eventos/`.

### 🛠️ 2.3 Tabelas da Silver

Desta vez **não declaramos o schema**: o Parquet já carrega os tipos.

```sql
CREATE TABLE silver.clientes
ENGINE = S3('http://minio:9000/lakehouse/silver/clientes/*.parquet', 'cursolab', 'cursolab', 'Parquet');

CREATE TABLE silver.eventos
ENGINE = S3('http://minio:9000/lakehouse/silver/eventos/*/*.parquet', 'cursolab', 'cursolab', 'Parquet');
```

```sql
DESCRIBE silver.eventos;

SELECT count(), min(event_ts), max(event_ts) FROM silver.eventos;

-- Quanto a Silver "encolheu" em relação à Bronze? (linhas removidas = duplicatas + bots)
SELECT
    (SELECT count() FROM bronze.eventos) AS linhas_bronze,
    (SELECT count() FROM silver.eventos) AS linhas_silver,
    linhas_bronze - linhas_silver        AS removidas;
```

Compare o **tamanho** dos arquivos (JSON+gzip × Parquet) usando a coluna virtual `_size`:

```sql
SELECT 'bronze (json.gz)' AS camada, formatReadableSize(sum(_size)) AS tamanho
FROM (SELECT DISTINCT _path, _size FROM bronze.eventos)
UNION ALL
SELECT 'silver (parquet)', formatReadableSize(sum(_size))
FROM (SELECT DISTINCT _path, _size FROM silver.eventos);
```

<!-- desafio:2 -->
## 🧠 Desafio 2: Silver de produtos 

Agora é com você: escreva o `INSERT INTO FUNCTION s3(...)` que gera **`lakehouse/silver/produtos/produtos.parquet`** e depois crie a tabela **`silver.produtos`**.

A Gold depende desse arquivo, então ele precisa respeitar este **contrato de dados**:

| Coluna | Tipo | Regra |
|---|---|---|
| `produto_id` | `UInt32` | vem de `id_produto` |
| `nome` | `String` | sem espaços nas pontas |
| `categoria` | `String` | padronizada: `Eletrônicos`, `Casa`, `Moda`, `Esportes`, `Livros`, `Beleza` (**exatamente 6 valores**) |
| `marca` | `String` | |
| `preco` | `Decimal(10,2)` | **atenção aos formatos** do preço na Bronze |
| `ativo` | `UInt8` | `1` = ativo, `0` = inativo |
| `atualizado_em` | `DateTime` | |
| | | **uma linha por produto**: a versão mais recente |

Valide o resultado com:

```sql
SELECT count(), uniqExact(produto_id) FROM silver.produtos;              -- devem ser iguais (500)
SELECT categoria, count() FROM silver.produtos GROUP BY categoria;       -- exatamente 6 linhas
SELECT min(preco), max(preco), sum(ativo) FROM silver.produtos;          -- preços entre ~20 e ~9.000
```

<details><summary>💡 Dica: funções úteis</summary>

* `trim`, `lowerUTF8`, `initcapUTF8`
* `replaceAll(texto, 'de', 'para')`, `position(texto, ',')`, `multiIf(...)`
* `lower(ativo) IN (...)`
* Na dúvida sobre o formato do preço: `SELECT preco FROM bronze.produtos WHERE preco LIKE '%,%' LIMIT 10`
</details>

---

# Parte 3 - 🥇 Gold: modelo estrela 

<!-- desafio:3 -->
## 🧠 Desafio 3: Pense antes de modelar 

Antes de criar as tabelas, discuta com o grupo e **anote as respostas**:

1. Qual é o **grão** (o que representa **uma linha**) da `fato_eventos`? E de uma `fato_vendas`?
2. Na Silver trocamos `NULL` por `0` em `cliente_id` e `produto_id`. Por que, num modelo estrela, é melhor ter uma linha **"membro desconhecido"** (id `0`) na dimensão do que deixar a FK nula?
3. A `fato_eventos` terá `ORDER BY (event_type, toDate(event_ts), produto_id)`. Que tipo de consulta essa ordenação **favorece**? E se a maioria das consultas fosse "**tudo do cliente X**"?
4. Por que as dimensões usam `ReplacingMergeTree` e a fato usa `MergeTree`?

### 🛠️ 3.1 dim_data

Gerada **inteiramente em SQL**, sem nenhum arquivo de origem:

```sql
CREATE TABLE gold.dim_data
(
    data_id          UInt32,                  -- AAAAMMDD
    data             Date,
    ano              UInt16,
    trimestre        UInt8,
    mes              UInt8,
    nome_mes         LowCardinality(String),
    dia              UInt8,
    dia_semana       UInt8,                   -- 1 = segunda ... 7 = domingo
    nome_dia_semana  LowCardinality(String),
    fim_de_semana    UInt8
)
ENGINE = MergeTree
ORDER BY data_id;

INSERT INTO gold.dim_data
SELECT
    toYYYYMMDD(d),
    d,
    toYear(d),
    toQuarter(d),
    toMonth(d),
    ['Janeiro','Fevereiro','Março','Abril','Maio','Junho','Julho',
     'Agosto','Setembro','Outubro','Novembro','Dezembro'][toMonth(d)],
    toDayOfMonth(d),
    toDayOfWeek(d),
    ['Segunda','Terça','Quarta','Quinta','Sexta','Sábado','Domingo'][toDayOfWeek(d)],
    toDayOfWeek(d) >= 6
FROM (SELECT toDate('2024-01-01') + number AS d FROM numbers(365 * 4));

SELECT * FROM gold.dim_data WHERE data = today();
```

### 🛠️ 3.2 dim_cliente

```sql
CREATE TABLE gold.dim_cliente
(
    cliente_id     UInt32,
    nome           String,
    email          Nullable(String),
    cidade         LowCardinality(String),
    uf             LowCardinality(String),
    regiao         LowCardinality(String),
    segmento       LowCardinality(String),
    dt_cadastro    Date,
    atualizado_em  DateTime
)
ENGINE = ReplacingMergeTree(atualizado_em)   -- mesma chave: fica a versão com maior atualizado_em
ORDER BY cliente_id;

-- Membro desconhecido
INSERT INTO gold.dim_cliente VALUES
    (0, 'Visitante anônimo', NULL, 'N/A', 'N/A', 'N/A', 'N/A', '1970-01-01', '1970-01-01 00:00:00');

INSERT INTO gold.dim_cliente
SELECT
    cliente_id, nome, email, cidade, uf,
    multiIf(uf IN ('SP','RJ','MG','ES'),                               'Sudeste',
            uf IN ('PR','SC','RS'),                                    'Sul',
            uf IN ('BA','PE','CE','MA','PB','RN','AL','SE','PI'),      'Nordeste',
            uf IN ('DF','GO','MT','MS'),                               'Centro-Oeste',
            uf IN ('AM','PA','AC','RO','RR','AP','TO'),                'Norte',
            'Desconhecida') AS regiao,
    segmento, dt_cadastro, atualizado_em
FROM silver.clientes;

SELECT regiao, uf, count() FROM gold.dim_cliente GROUP BY regiao, uf ORDER BY regiao, uf;
```

### 🛠️ 3.3 dim_produto

Depende do **Desafio 2** (`silver.produtos`).

```sql
CREATE TABLE gold.dim_produto
(
    produto_id     UInt32,
    nome           String,
    categoria      LowCardinality(String),
    marca          LowCardinality(String),
    preco_lista    Decimal(10, 2),
    faixa_preco    LowCardinality(String),
    ativo          UInt8,
    atualizado_em  DateTime
)
ENGINE = ReplacingMergeTree(atualizado_em)
ORDER BY produto_id;

INSERT INTO gold.dim_produto VALUES
    (0, 'Sem produto (home/busca)', '(sem produto)', 'N/A', 0, 'N/A', 1, '1970-01-01 00:00:00');

INSERT INTO gold.dim_produto
SELECT
    produto_id, nome, categoria, marca,
    preco AS preco_lista,
    multiIf(preco < 100, '1. até R$100',
            preco < 500, '2. R$100-500',
            preco < 2000, '3. R$500-2000',
            '4. acima de R$2000') AS faixa_preco,
    ativo, atualizado_em
FROM silver.produtos;

SELECT categoria, faixa_preco, count() FROM gold.dim_produto GROUP BY ALL ORDER BY ALL;
```

### 🛠️ 3.4 fato_eventos

```sql
CREATE TABLE gold.fato_eventos
(
    event_id        UUID,
    event_ts        DateTime64(3, 'America/Sao_Paulo'),
    data_id         UInt32 MATERIALIZED toYYYYMMDD(event_ts),  -- FK para dim_data, calculada sozinha
    session_id      String,
    cliente_id      UInt32,                                     -- FK dim_cliente (0 = anônimo)
    produto_id      UInt32,                                     -- FK dim_produto (0 = sem produto)
    pedido_id       String,
    event_type      LowCardinality(String),
    dispositivo     LowCardinality(String),
    canal           LowCardinality(String),
    quantidade      UInt16,
    preco_unitario  Decimal(10, 2),
    valor_total     Decimal(12, 2),
    origem          LowCardinality(String),                     -- 'batch' ou 'stream'
    ingestao_ts     DateTime DEFAULT now()
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(event_ts)
ORDER BY (event_type, toDate(event_ts), produto_id);
```

> 💡 `MATERIALIZED`: a coluna é **calculada pelo ClickHouse** a cada INSERT e não aparece no `SELECT *` (mas pode ser consultada pelo nome).

Carga do histórico a partir da Silver:

```sql
INSERT INTO gold.fato_eventos
    (event_id, event_ts, session_id, cliente_id, produto_id, pedido_id, event_type,
     dispositivo, canal, quantidade, preco_unitario, valor_total, origem)
SELECT
    toUUID(event_id), event_ts, session_id, cliente_id, produto_id, pedido_id, event_type,
    dispositivo, canal, quantidade, preco_unitario, valor_total,
    'batch' AS origem
FROM silver.eventos;

SELECT event_type, formatReadableQuantity(count()) AS eventos
FROM gold.fato_eventos
GROUP BY event_type
ORDER BY count() DESC;
```

### 🛠️ 3.5 Consultas no modelo estrela

**Receita por categoria e região** (JOIN clássico fato × dimensões):

```sql
SELECT
    p.categoria,
    c.regiao,
    uniqExact(f.pedido_id)  AS pedidos,
    sum(f.valor_total)      AS receita
FROM gold.fato_eventos AS f
INNER JOIN gold.dim_produto AS p FINAL ON f.produto_id = p.produto_id
INNER JOIN gold.dim_cliente AS c FINAL ON f.cliente_id = c.cliente_id
WHERE f.event_type = 'purchase'
GROUP BY p.categoria, c.regiao
ORDER BY receita DESC
LIMIT 15;
```

> `FINAL` força o ClickHouse a aplicar a deduplicação da `ReplacingMergeTree` na leitura, garantindo **uma versão por chave** mesmo antes do merge em background.

**Vendas por dia da semana** (usando a `dim_data`):

```sql
SELECT
    d.dia_semana,
    d.nome_dia_semana,
    uniqExact(f.pedido_id) AS pedidos,
    sum(f.valor_total)     AS receita,
    round(receita / pedidos, 2) AS ticket_medio
FROM gold.fato_eventos AS f
INNER JOIN gold.dim_data AS d ON f.data_id = d.data_id
WHERE f.event_type = 'purchase'
GROUP BY d.dia_semana, d.nome_dia_semana
ORDER BY d.dia_semana;
```

### 🛠️ 3.6 Dicionários: dimensões em memória

No ClickHouse, a tabela da **direita** de um JOIN é carregada em memória **a cada consulta**. Para dimensões consultadas o tempo todo, a alternativa é um **dicionário**: a dimensão fica em memória **permanentemente** e é acessada com `dictGet()`.

```sql
CREATE DICTIONARY gold.dict_produto
(
    produto_id  UInt64,
    nome        String,
    categoria   String,
    marca       String,
    faixa_preco String
)
PRIMARY KEY produto_id
SOURCE(CLICKHOUSE(
    QUERY 'SELECT produto_id, nome, categoria, marca, faixa_preco FROM gold.dim_produto FINAL'
    USER 'admin' PASSWORD 'admin'))
LAYOUT(HASHED())
LIFETIME(MIN 30 MAX 60);      -- recarrega a cada 30-60 segundos

CREATE DICTIONARY gold.dict_cliente
(
    cliente_id  UInt64,
    uf          String,
    regiao      String,
    segmento    String
)
PRIMARY KEY cliente_id
SOURCE(CLICKHOUSE(
    QUERY 'SELECT cliente_id, uf, regiao, segmento FROM gold.dim_cliente FINAL'
    USER 'admin' PASSWORD 'admin'))
LAYOUT(HASHED())
LIFETIME(MIN 30 MAX 60);
```

A mesma consulta de receita, agora **sem JOIN**:

```sql
SELECT
    dictGet('gold.dict_produto', 'categoria', produto_id) AS categoria,
    dictGet('gold.dict_cliente', 'regiao',    cliente_id) AS regiao,
    uniqExact(pedido_id) AS pedidos,
    sum(valor_total)     AS receita
FROM gold.fato_eventos
WHERE event_type = 'purchase'
GROUP BY categoria, regiao
ORDER BY receita DESC
LIMIT 15;

SELECT name, status, element_count, formatReadableSize(bytes_allocated) AS memoria, last_successful_update_time
FROM system.dictionaries
WHERE database = 'gold';
```

<!-- desafio:4 -->
## 🧠 Desafio 4: fato_vendas 

A área comercial não quer saber de `page_view`: quer uma **fato de vendas** com grão **item de pedido**.

1. Crie a tabela **`gold.fato_vendas`** com as colunas: `pedido_id`, `venda_ts`, `data_id`, `cliente_id`, `produto_id`, `dispositivo`, `canal`, `quantidade`, `preco_unitario`, `valor_total` (pode acrescentar colunas técnicas, se achar útil). Escolha a engine e o `ORDER BY` e **justifique**.
2. Crie uma **Materialized View** `gold.mv_fato_vendas` que alimenta a `fato_vendas` **automaticamente** a cada INSERT na `fato_eventos` (só `purchase`).
3. A MV só enxerga **inserts novos**. Faça o **backfill** do histórico que já está na `fato_eventos`.
4. Valide: a receita total da `fato_vendas` precisa bater com `sum(valor_total)` dos `purchase` da `fato_eventos`.

> ⚠️ Faça este desafio **antes** da Parte 4. Assim os eventos do streaming já vão cair na `fato_vendas` automaticamente.

<details><summary>💡 Dica</summary>

A sintaxe é `CREATE MATERIALIZED VIEW nome TO tabela_destino AS SELECT ... FROM tabela_origem WHERE ...`. Reveja a aula 25 (`votes_per_day_mv`).
</details>

---

# Parte 4 - ⚡ Streaming Kafka → ClickHouse 

O site manda eventos em JSON para o tópico `clickstream.eventos`. O ClickHouse vai **consumir o tópico sozinho**, sem Kafka Connect, Spark ou NiFi:

```text
Kafka ──► bronze.kafka_eventos (Engine Kafka: o "consumidor")
              │
              ├──► mv_kafka_fato_eventos ──► gold.fato_eventos ──► mv_fato_vendas ──► gold.fato_vendas
              │                                      └──► (Parte 5) agregados
              └──► mv_kafka_erros ──► gold.kafka_erros (mensagens inválidas)
```

> 💡 A tabela com engine **Kafka não armazena nada**: ela é um **consumidor**. Cada mensagem lida é entregue às Materialized Views ligadas a ela, e são as MVs que gravam nas tabelas de verdade.

### 🛠️ 4.1 Iniciando o producer

No Jupyter, abra o **`02-producer-clickstream.ipynb`** e execute as células até **"▶️ Iniciar"**. O producer roda em segundo plano.

Confira as mensagens chegando no tópico:

```sh
docker exec -it kafka-broker kafka-console-consumer \
  --bootstrap-server kafka-broker:29092 --topic clickstream.eventos --max-messages 5
```

<!-- producer:start -->

### 🛠️ 4.2 Tabela consumidora (Engine Kafka)

Com `kafka_handle_error_mode = 'stream'`, uma mensagem inválida **não trava o consumo**: ela chega com as colunas virtuais `_error` e `_raw_message` preenchidas.

```sql
CREATE TABLE bronze.kafka_eventos
(
    event_id    String,
    ts          Int64,
    session_id  String,
    id_cliente  Nullable(UInt32),
    id_produto  Nullable(UInt32),
    event_type  String,
    device      String,
    utm_source  String,
    qtd         Nullable(UInt16),
    preco       Nullable(Float64),
    pedido_id   Nullable(String),
    user_agent  String
)
ENGINE = Kafka
SETTINGS
    kafka_broker_list        = 'kafka-broker:29092',
    kafka_topic_list         = 'clickstream.eventos',
    kafka_group_name         = 'clickhouse-fiashop',
    kafka_format             = 'JSONEachRow',
    kafka_num_consumers      = 1,
    kafka_handle_error_mode  = 'stream';
```

### 🛠️ 4.3 Tabela de erros (dead letter)

```sql
CREATE TABLE gold.kafka_erros
(
    recebido_em  DateTime DEFAULT now(),
    topico       LowCardinality(String),
    particao     UInt64,
    offset       UInt64,
    mensagem     String,
    erro         String
)
ENGINE = MergeTree
ORDER BY recebido_em
TTL recebido_em + INTERVAL 7 DAY;      -- erros são apagados sozinhos depois de 7 dias

CREATE MATERIALIZED VIEW gold.mv_kafka_erros TO gold.kafka_erros AS
SELECT
    _topic        AS topico,
    _partition    AS particao,
    _offset       AS offset,
    _raw_message  AS mensagem,
    _error        AS erro
FROM bronze.kafka_eventos
WHERE length(_error) > 0;
```

### 🛠️ 4.4 MV Kafka → fato_eventos

Repare que são **as mesmas regras da Silver** (tipos, nomes, bots), agora aplicadas **mensagem a mensagem**:

```sql
CREATE MATERIALIZED VIEW gold.mv_kafka_fato_eventos TO gold.fato_eventos AS
SELECT
    toUUIDOrZero(event_id)                                AS event_id,
    fromUnixTimestamp64Milli(ts, 'America/Sao_Paulo')     AS event_ts,
    session_id,
    ifNull(id_cliente, 0)                                 AS cliente_id,
    ifNull(id_produto, 0)                                 AS produto_id,
    ifNull(pedido_id, '')                                 AS pedido_id,
    lower(trim(event_type))                               AS event_type,
    device                                                AS dispositivo,
    utm_source                                            AS canal,
    ifNull(qtd, 0)                                        AS quantidade,
    CAST(toString(ifNull(preco, 0)) AS Decimal(10, 2))    AS preco_unitario,
    CAST(quantidade * preco_unitario AS Decimal(12, 2))   AS valor_total,
    'stream'                                              AS origem
FROM bronze.kafka_eventos
WHERE length(_error) = 0
  AND user_agent NOT ILIKE '%bot%';
```

> A partir deste momento o ClickHouse começa a consumir. Como é um consumer group novo, ele lê o tópico **desde o início**.

### 🛠️ 4.5 Acompanhando o streaming

Execute algumas vezes, com alguns segundos de intervalo:

```sql
SELECT
    origem,
    count()                          AS eventos,
    max(event_ts)                    AS ultimo_evento,
    dateDiff('second', max(ingestao_ts), now()) AS segundos_desde_ultima_carga
FROM gold.fato_eventos
GROUP BY origem;
```

> ⏳ Os eventos chegam **no tempo real da sessão**: quem acabou de entrar no site leva alguns minutos navegando até comprar. Por isso, os primeiros `purchase` aparecem **de 3 a 5 minutos** depois de iniciar o producer.

```sql
-- Vendas em tempo real (últimos 10 minutos)
SELECT
    toStartOfMinute(event_ts)                              AS minuto,
    count()                                                AS itens_vendidos,
    sum(valor_total)                                       AS receita
FROM gold.fato_eventos
WHERE event_type = 'purchase' AND origem = 'stream'
  AND event_ts >= now() - INTERVAL 10 MINUTE
GROUP BY minuto
ORDER BY minuto;
```

```sql
-- O consumidor está saudável?
SELECT database, table, consumer_id, assignments.topic, assignments.current_offset,
       num_messages_read, last_poll_time, exceptions.text
FROM system.kafka_consumers
FORMAT Vertical;

-- Mensagens inválidas capturadas
SELECT recebido_em, particao, offset, mensagem, substring(erro, 1, 80) AS erro
FROM gold.kafka_erros
ORDER BY recebido_em DESC
LIMIT 5;
```


---

# Parte 5 - 📊 Agregados em tempo real

A `fato_eventos` cresce sem parar. Um dashboard que recalcula tudo a partir dela a cada 5 segundos vai ficar **lento e caro**.
A solução é **pré-agregar** durante a ingestão com `AggregatingMergeTree`.

> 💡 Na aula 25 usamos `SummingMergeTree`, que só sabe **somar**. A `AggregatingMergeTree` guarda o **estado intermediário** de qualquer agregação (`uniq`, `avg`, `quantile`...), e esses estados podem ser **combinados** depois. Contagem de distintos não pode ser somada (o mesmo usuário em dois minutos seria contado duas vezes), mas **estados** de `uniq` podem ser mesclados.

### 🛠️ 5.1 Tabela de agregados por hora

```sql
CREATE TABLE gold.agg_eventos_hora
(
    hora        DateTime('America/Sao_Paulo'),
    categoria   LowCardinality(String),
    event_type  LowCardinality(String),
    dispositivo LowCardinality(String),
    eventos     AggregateFunction(count),
    sessoes     AggregateFunction(uniq, String),
    receita     AggregateFunction(sum, Decimal(12, 2))
)
ENGINE = AggregatingMergeTree
PARTITION BY toYYYYMM(hora)
ORDER BY (hora, categoria, event_type, dispositivo);

CREATE MATERIALIZED VIEW gold.mv_agg_eventos_hora TO gold.agg_eventos_hora AS
SELECT
    toStartOfHour(event_ts)                                AS hora,
    dictGet('gold.dict_produto', 'categoria', produto_id)  AS categoria,
    event_type,
    dispositivo,
    countState()                                           AS eventos,
    uniqState(session_id)                                  AS sessoes,
    sumState(valor_total)                                  AS receita
FROM gold.fato_eventos
GROUP BY hora, categoria, event_type, dispositivo;
```

> Repare no encadeamento: **Kafka → MV → fato_eventos → MV → agg_eventos_hora**. Um INSERT na fato dispara as MVs dela.
> A linha da **hora atual** continua sendo atualizada a cada mensagem que chega: o agregado é horário, mas está **em tempo real**.

### 🛠️ 5.2 Consultando o agregado

Os estados são lidos com o sufixo **`-Merge`**:

```sql
SELECT
    hora,
    countMerge(eventos)     AS eventos,
    uniqMerge(sessoes)      AS sessoes,
    sumMerge(receita)       AS receita
FROM gold.agg_eventos_hora
WHERE hora >= now() - INTERVAL 3 HOUR
GROUP BY hora
ORDER BY hora;
```

Agora a receita **por dia** dos últimos 30 dias:

```sql
SELECT
    toDate(hora)        AS dia,
    sumMerge(receita)   AS receita
FROM gold.agg_eventos_hora
GROUP BY dia
ORDER BY dia;
```

### 🧠 Pare e pense (2 min)

A consulta acima deveria mostrar **30 dias** de receita... mas mostra só **hoje**. Por quê? Como corrigir **sem contar o streaming duas vezes**?

<details><summary>✅ Resposta + correção (abra depois de discutir)</summary>

Uma Materialized View **só processa os INSERTs que acontecem depois que ela foi criada**. O histórico (`origem = 'batch'`) foi carregado na Parte 3, antes de a MV existir.
A correção é um **backfill** só do que a MV não viu. O stream fica de fora porque a MV já está cuidando dele:

```sql
INSERT INTO gold.agg_eventos_hora
SELECT
    toStartOfHour(event_ts)                                AS hora,
    dictGet('gold.dict_produto', 'categoria', produto_id)  AS categoria,
    event_type,
    dispositivo,
    countState(),
    uniqState(session_id),
    sumState(valor_total)
FROM gold.fato_eventos
WHERE origem = 'batch'
GROUP BY hora, categoria, event_type, dispositivo;
```

Rode de novo a consulta de receita por dia.
</details>

### 🛠️ 5.3 Quanto ganhamos?

A mesma pergunta ("receita e sessões por categoria nos últimos 30 dias") respondida pela fato e pelo agregado:

```sql
-- (A) direto na fato
SELECT
    dictGet('gold.dict_produto', 'categoria', produto_id) AS categoria,
    uniq(session_id)  AS sessoes,
    sum(valor_total)  AS receita
FROM gold.fato_eventos
GROUP BY categoria
ORDER BY receita DESC;

-- (B) no agregado
SELECT
    categoria,
    uniqMerge(sessoes)  AS sessoes,
    sumMerge(receita)   AS receita
FROM gold.agg_eventos_hora
GROUP BY categoria
ORDER BY receita DESC;
```

```sql
SYSTEM FLUSH LOGS;

SELECT
    if(query ILIKE '%agg_eventos_hora%', 'B - agregado', 'A - fato') AS fonte,
    formatReadableQuantity(read_rows) AS linhas_lidas,
    formatReadableSize(read_bytes)    AS bytes_lidos,
    query_duration_ms
FROM system.query_log
WHERE type = 'QueryFinish'
  AND query ILIKE '%GROUP BY categoria%ORDER BY receita DESC%'
  AND query NOT ILIKE '%system.query_log%'
ORDER BY event_time DESC
LIMIT 2;
```

### 🧠 Pare e pense: por que não agregar por **minuto**?

O dashboard "tempo real" não ficaria melhor com um agregado **por minuto**? Antes de abrir a resposta, faça a conta: quantos eventos a FIA Shop recebe por minuto (`SELECT count() / (30 * 24 * 60) FROM gold.fato_eventos`)? Quantas combinações de `categoria × event_type × dispositivo` existem?

<details><summary>✅ Resposta</summary>

São só ~20 a 30 eventos por minuto, espalhados por até 7 × 5 × 3 = 105 combinações. Por minuto, quase **cada evento viraria uma linha** do agregado, e cada linha ainda carrega um estado de `uniq`. O agregado ficaria **maior** que a própria fato! (Nós testamos: por minuto, a consulta lia **mais bytes** que a fato.)

**Regra prática:** a granularidade do agregado é escolhida pela **razão de redução** (linhas da fato ÷ linhas do agregado). Num e-commerce com milhões de eventos por minuto, agregar por minuto faz todo o sentido. Aqui, hora é o ponto certo. Para "os últimos 10 minutos", a própria fato responde rápido, porque está ordenada por tipo e data.
</details>

> 💬 Os resultados de **receita** são idênticos. E os de **sessões**? Por que podem diferir um pouco? (Dica: compare `uniq` com `uniqExact`.)

<!-- desafio:6 -->
## 🧠 Desafio 6: Agregado de receita por hora × UF × canal 

O time de marketing quer um painel com **receita, número de pedidos e itens vendidos por hora, UF e canal**, atualizado em tempo real.

1. Crie a tabela **`gold.agg_vendas_hora_uf`** (`AggregatingMergeTree`). Para a contagem de pedidos, use `uniqExact`.
2. Crie a MV que a alimenta. **Pergunta de design:** a MV deve ler da `fato_eventos` ou da `fato_vendas`? Por quê?
3. Faça o backfill **sem duplicar** o que a MV já processou.
4. Responda: **quais as 5 UFs com maior receita via canal `pago` nas últimas 24 horas?**

<!-- desafio:7 -->
## 🧠 Desafio 7: Funil de conversão por dispositivo 

O ClickHouse tem uma função pronta para funis: **`windowFunnel(janela_em_segundos)(timestamp, cond1, cond2, ...)`**. Para cada grupo (aqui, cada **sessão**), ela devolve **até qual etapa** a sequência chegou, em ordem e dentro da janela.

1. Monte o funil dos **últimos 7 dias** com as etapas: `page_view` **de um produto** → `add_to_cart` → `checkout` → `purchase` (janela de 1 hora).
2. Mostre, **por dispositivo**: sessões em cada etapa e a **taxa de conversão** (% de sessões que viram produto e chegaram à compra).
3. Qual dispositivo converte melhor? Em qual etapa o mobile perde mais gente?

<details><summary>💡 Dica</summary>

* `windowFunnel` **não aceita `DateTime64`**: converta com `toDateTime(event_ts)`.
* Faça em dois níveis: uma subconsulta agrupada por `session_id` (que devolve o nível do funil) e, por fora, `countIf(nivel >= N)`.
</details>


---

# Parte 6 - 🥇 Gold de volta ao Lake 

Nem todo consumidor fala com o ClickHouse: o time de Data Science usa Spark/DuckDB e o BI corporativo lê do lake.
Vamos **publicar um mart** (tabela desnormalizada, pronta para consumo) na camada Gold do MinIO:

```sql
INSERT INTO FUNCTION s3(
    'http://minio:9000/lakehouse/gold/vendas_diarias/vendas_diarias.parquet',
    'cursolab', 'cursolab', 'Parquet')
SELECT
    d.data,
    d.nome_dia_semana,
    d.fim_de_semana,
    p.categoria,
    p.faixa_preco,
    c.regiao,
    c.segmento,
    f.canal,
    f.dispositivo,
    uniqExact(f.pedido_id)  AS pedidos,
    sum(f.quantidade)       AS itens,
    sum(f.valor_total)      AS receita
FROM gold.fato_eventos AS f
INNER JOIN gold.dim_data    AS d       ON f.data_id    = d.data_id
INNER JOIN gold.dim_produto AS p FINAL ON f.produto_id = p.produto_id
INNER JOIN gold.dim_cliente AS c FINAL ON f.cliente_id = c.cliente_id
WHERE f.event_type = 'purchase'
GROUP BY ALL
SETTINGS s3_truncate_on_insert = 1;
```

```sql
-- Qualquer motor que leia Parquet consegue consultar (ClickHouse, DuckDB, Trino, Spark...)
SELECT categoria, sum(receita) AS receita
FROM s3('http://minio:9000/lakehouse/gold/vendas_diarias/*.parquet', 'cursolab', 'cursolab', 'Parquet')
GROUP BY categoria
ORDER BY receita DESC;
```

> 🎁 **Extra:** abra o container `duckdb` (aula 27) e leia o mesmo arquivo com `read_parquet('s3://lakehouse/gold/vendas_diarias/*.parquet')`.

### 🛠️ Encerrando

No notebook 02, execute **"⏹️ Parar"**. Depois:

```sh
docker compose stop jupyter-clickstream kafka-broker zookeeper
```
---

## Referências

* https://clickhouse.com/docs/integrations/s3
* https://clickhouse.com/docs/integrations/kafka/kafka-table-engine
* https://clickhouse.com/docs/engines/table-engines/mergetree-family/aggregatingmergetree
* https://clickhouse.com/docs/engines/table-engines/mergetree-family/replacingmergetree
* https://clickhouse.com/docs/sql-reference/dictionaries
* https://clickhouse.com/docs/sql-reference/aggregate-functions/parametric-functions#windowfunnel
* https://clickhouse.com/docs/materialized-view/incremental-materialized-view

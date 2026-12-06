# Laboratório de Apache Airflow 3

Neste laboratório de 120 minutos, você opera o pipeline de pedidos de um marketplace. A prática começa com a definição de uma DAG e termina com uma carga verificável da API de pedidos no MySQL. Os dados são sintéticos e todos os serviços e arquivos usados pelos exercícios ficam no ambiente Docker local.

## Instalação e primeira execução

1. Instale e inicie o Docker Desktop no macOS ou Windows. No Linux, use Docker Desktop ou Docker Engine com o plugin Compose. No Windows, use o Docker Desktop com contêineres Linux e escolha Prompt de Comando (CMD) ou PowerShell. Se preferir Bash, use o WSL2 com a integração do Docker Desktop habilitada. [Instalação do Docker](https://docs.docker.com/get-docker/) · [Instalação do Compose](https://docs.docker.com/compose/install/)
2. Abra o terminal na pasta do laboratório que você recebeu. É a pasta que contém `compose.yaml` e este README. Use sua própria cópia dos arquivos, pois você vai editar uma DAG.
3. Verifique o Docker e inicie o ambiente. O primeiro build baixa as imagens do Airflow, da API, do MySQL e do uv, além da dependência Python registrada no lockfile. Essa etapa requer acesso à internet.

```text
docker info
docker compose version
docker compose up -d --build --wait
docker compose ps
```

Os serviços `airflow`, `api` e `mysql` devem aparecer como `healthy`. A primeira inicialização prepara os dados de `2025-01-02`. Nas próximas sessões, `docker compose up -d --wait` reaproveita a imagem pronta. Use `--build` se o Dockerfile, o `uv.lock`, os utilitários de `lab/` ou os testes mudarem.

A API também está disponível no navegador. A [página inicial da API](http://localhost:8000/) lista os endpoints. Abra o [exemplo de pedidos](http://localhost:8000/pedidos?partition=2025-01-02) para ver o JSON com três pedidos ou consulte a [saúde da API](http://localhost:8000/health).

4. Abra [http://localhost:8080](http://localhost:8080). Entre como `admin` usando o valor da chave `admin` no JSON retornado pelo comando abaixo.

```text
docker compose exec airflow cat /opt/airflow/lab_state/simple_auth_manager_passwords.json.generated
```

5. Confira a instalação. A versão esperada é `3.0.6`. A lista deve conter `fia_pedidos_fundamentos`. Se a cópia da aula já incluir `dags/01_erro_de_importacao.py`, o `NameError` desse arquivo faz parte do primeiro exercício.

```text
docker compose exec airflow airflow version
docker compose exec airflow airflow dags list
docker compose exec airflow airflow dags list-import-errors
```

Para executar o primeiro pipeline e conferir sua saída, siga o [exercício 2](#2-fundamentos-taskflow-e-idempotência--20-min). O exercício 1 é o ponto de partida do roteiro em aula.

### Escolha do terminal

Os blocos de comandos sem indicação de terminal funcionam em **CMD**, **PowerShell** e **Bash/Zsh**. Quando houver três versões, execute apenas a do seu terminal. No PowerShell do Windows, `--%` passa o JSON do Airflow ao Docker com as aspas internas intactas. [Sintaxe de argumentos do PowerShell](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_parsing#the-stop-parsing-token)

Para entrar na pasta pelo terminal, troque o caminho do exemplo pelo seu.

**CMD**
```bat
cd /d "C:\caminho\30.Airflow"
```

**PowerShell**
```powershell
Set-Location "C:\caminho\30.Airflow"
```

**Bash/Zsh**
```bash
cd "/caminho/para/30.Airflow"
```

## Dependências e configuração

| Item | Onde é configurado | Papel no laboratório |
| --- | --- | --- |
| Docker e Compose | Seu computador | Constroem a imagem, iniciam o serviço e mantêm os volumes. |
| Airflow 3.0.6 e Python 3.11 | Imagem `apache/airflow:3.0.6-python3.11` | Executam as DAGs e a CLI. O provider Standard fornece o `FileSensor` e Pendulum trata as datas. |
| UI/API, Scheduler, LocalExecutor, DAG Processor e Triggerer | Serviço `airflow` | A interface mostra as execuções. O Scheduler agenda tasks, o LocalExecutor as executa, o DAG Processor importa os arquivos e o Triggerer monitora sensores em `deferred`. |
| SQLite e volume `airflow_state` | `/opt/airflow/lab_state` | Persistem os metadados, o histórico e o arquivo da senha. |
| Volume `lab_data` | `/opt/airflow/lab_data` | Armazena as entradas, os marcadores do fornecedor e as saídas. A Connection `fs_fia` aponta para esse volume. |
| uv e PyMySQL | `pyproject.toml` e `uv.lock` | O uv instala o driver MySQL com a versão e os hashes do lockfile durante o build. As dependências do Airflow vêm da imagem oficial fixada no Dockerfile. |
| API de pedidos | Serviço `api` e `lab/api_pedidos.py` | Fornece dados sintéticos por HTTP e simula uma resposta 503. |
| MySQL 8.4 | Serviço `mysql`, Connection `mysql_fia` e volume `mysql_data` | Recebe o resultado da ingestão no banco `marketplace`. O SQLite continua sendo o metastore do Airflow. |
| Porta da interface | `AIRFLOW_PORT`, padrão `8080` | Publica a interface do Airflow em `127.0.0.1`. |
| Porta da API | `API_PORT`, padrão `8000` | Publica a API em `127.0.0.1`. As DAGs usam `http://api:8000` dentro do Compose. |

A imagem do laboratório inclui Python, uv, bibliotecas e testes. Para executar a aula, basta instalar Docker e Compose. A configuração já está no projeto. Consulte o [Dockerfile](Dockerfile) e o [compose.yaml](compose.yaml) para ver a imagem e as variáveis usadas.

### Dependências Python com uv

Para manter as dependências, edite [pyproject.toml](pyproject.toml), rode `uv lock` com o uv instalado na sua máquina e reconstrua a imagem com `docker compose up -d --build --wait`. O Dockerfile exporta as dependências de `uv.lock` em modo bloqueado e instala com verificação de hashes. A API usa a biblioteca padrão do Python.

## O que há no projeto

| Local | Conteúdo |
| --- | --- |
| [dags/](dags/) | Arquivos que o Airflow importa. `02_fundamentos.py` é a DAG inicial. A cópia recebida pode trazer outros exercícios já carregados. |
| [solucoes/](solucoes/) | Exemplos que você copia para `dags/` à medida que avança. Uma cópia em `dags/` é detectada automaticamente após alguns segundos. |
| [lab/lab_data.py](lab/lab_data.py) | CLI com `seed` para preparar pedidos, `ready` para liberar o sensor, `liquidacoes` para simular o provedor e `resumo` para conferir as saídas. |
| [lab/api_pedidos.py](lab/api_pedidos.py) e [lab/pedidos_api.py](lab/pedidos_api.py) | Servidor HTTP local e cliente que consulta, valida e devolve os pedidos. |
| [lab/fia_lab_utils.py](lab/fia_lab_utils.py) | Funções compartilhadas de partição, leitura, validação e publicação atômica de CSVs. |
| [tests/](tests/) | Testes dos utilitários e das dependências da DAG de fundamentos. |

Uma **DAG** define o fluxo e suas dependências. O nome com prefixo numérico identifica o arquivo da aula. Na UI e na CLI do Airflow, procure pelo **`dag_id`** indicado em cada exercício. Uma execução tem seu próprio **`run_id`**. A **partição** seleciona os dados de uma data específica. O **XCom** transporta informações entre tasks.

As saídas CSV ficam no volume de dados. `gold` guarda o pipeline de fundamentos, `gold_bad` o incidente, `gold_fixed` a refatoração, `gold_retry` a publicação após a nova tentativa, `gold_backfill` os pedidos históricos e `gold_conciliado` o fechamento financeiro. `stage_api` guarda o lote intermediário da carga MySQL. Cada camada usa um CSV por partição.

## Roteiro de aula

| Tempo | Exercício | Evidência para levar à próxima etapa |
| --- | --- | --- |
| 00–10 min | 1. Diagnosticar o parsing e testar pela CLI | Arquivo, linha e exceção, seguidos de uma execução bem-sucedida |
| 10–30 min | 2. Estabelecer a publicação de referência | Contagem, total e hash mantidos após Clear |
| 30–45 min | 3. Investigar atraso e duplicação | Logs do sensor, XCom e aumento na contagem |
| 45–60 min | 4. Refatorar a espera e a publicação | Sensor em deferred e hash estável após reexecução |
| 60–70 min | 5. Recuperar uma falha transitória com retry | HTTP 503, `up_for_retry` e sucesso na segunda tentativa |
| 70–80 min | 6. Recuperar duas janelas por backfill | Pedidos publicados por janela, usados na conciliação |
| 80–90 min | 7. Investigar um fechamento verde incompleto | Execução em `success` com diferença de 1 pedido e 300 centavos |
| 90–100 min | 8. Bloquear a publicação e recuperar o fechamento | Falha explícita, saída preservada e republicação após correção |
| 100–120 min | 9. Carregar a API de pedidos no MySQL | Total conferido em SQL e reexecução sem duplicação |

Acompanhe os slides 38 e 39 da [aula de Apache Airflow](FIA_Apache_Airflow_Orquestrador.pptx) e use os tempos e comandos deste roteiro para a prática.

Os prefixos dos arquivos acompanham a sequência da prática. Na apresentação, as antigas referências a `01_fundamentos.py`, `02_incidente.py`, `03_refatorada.py` e `04_extensoes.py` correspondem, respectivamente, a `02_fundamentos.py`, `03_incidente.py`, `04_refatorada.py` e `extra_mapping_e_assets.py`.

### Como acompanhar uma execução

- Para as DAGs manuais de pedidos, despause a DAG e selecione **Trigger**. No campo JSON de configuração, use `{"partition":"2025-01-02"}`. Espere o estado `success` antes de conferir a saída.
- Para reexecutar uma task, abra a execução em **Grid**, selecione a task indicada e abra **Clear**. Desmarque a opção **Only Failed** caso esteja ativa e confirme que a prévia mostra só a instância selecionada. Espere que ela conclua novamente antes de medir.
- Os comandos `resumo` mostram linhas de dados sem o cabeçalho, soma em centavos e SHA-256. Sem `--partition`, eles usam `2025-01-02`.
- Para examinar estados pela CLI, use `airflow dags list-runs <dag_id>` e `airflow tasks states-for-dag-run <dag_id> <run_id>`. Abra os logs de cada task na UI para relacionar o erro à execução.

## 1. Parsing e teste de DAG pela CLI · 10 min

Copie o exemplo para carregar a versão com erro. Aguarde o DAG Processor detectar o arquivo. Na CLI ou em **DAG Import Errors**, identifique o arquivo, a linha e o `NameError`.

**CMD**

```bat
copy /Y "solucoes\01_erro_de_importacao.py" "dags"
```

**PowerShell**

```powershell
Copy-Item "solucoes\01_erro_de_importacao.py" -Destination "dags" -Force
```

**Bash/Zsh**

```bash
cp solucoes/01_erro_de_importacao.py dags/
```

Após o DAG Processor detectar o arquivo.

```text
docker compose exec airflow airflow dags list-import-errors
```

**CMD**

```bat
docker compose exec airflow airflow dags test fia_pedidos_fundamentos --conf "{\"partition\":\"2025-01-02\"}"
```

**PowerShell**

```powershell
docker --% compose exec airflow airflow dags test fia_pedidos_fundamentos --conf "{\"partition\":\"2025-01-02\"}"
```

**Bash/Zsh**

```bash
docker compose exec airflow airflow dags test fia_pedidos_fundamentos --conf '{"partition":"2025-01-02"}'
```

```text
docker compose exec airflow airflow dags list-runs fia_pedidos_fundamentos
docker compose exec airflow python -m unittest discover -s /opt/airflow/tests -v
```

`airflow dags test` executa a DAG de fundamentos e mostra os logs no terminal. Use o traceback para localizar e corrigir a referência inválida em `dags/01_erro_de_importacao.py`. Após a atualização, confirme que o erro saiu de `dags list-import-errors` e que `fia_dag_com_erro` entrou em `dags list`.

## 2. Fundamentos, TaskFlow e idempotência · 20 min

**Objetivo.** Ler as dependências de uma DAG, identificar a partição da execução e comprovar que a publicação é idempotente.

1. Abra [02_fundamentos.py](dags/02_fundamentos.py) e compare com o **Graph** de `fia_pedidos_fundamentos`. O encadeamento `extrair → transformar → publicar` vem dos retornos de referência nas chamadas decoradas com `@task`. Os CSVs ficam no volume. As referências seguem via XCom.
2. Dispare a DAG para `2025-01-02`. No log de `extrair`, compare `logical_date` com `partition`. A configuração explícita escolhe a partição mesmo quando o disparo manual não tem data lógica.

```text
docker compose exec airflow airflow dags unpause fia_pedidos_fundamentos
```

**CMD**

```bat
docker compose exec airflow airflow dags trigger fia_pedidos_fundamentos --conf "{\"partition\":\"2025-01-02\"}"
```

**PowerShell**

```powershell
docker --% compose exec airflow airflow dags trigger fia_pedidos_fundamentos --conf "{\"partition\":\"2025-01-02\"}"
```

**Bash/Zsh**

```bash
docker compose exec airflow airflow dags trigger fia_pedidos_fundamentos --conf '{"partition":"2025-01-02"}'
```

3. Rode o resumo, guarde o resultado, aplique **Clear** em `publicar` e compare após o sucesso.

```text
docker compose exec airflow python -m lab_data resumo gold
```

**Evidência esperada.** O CSV `gold/2025-01-02/pedidos.csv` tem **3 registros** e soma **600 centavos**. O hash deve ser igual após o **Clear** com os mesmos dados e código.

Prepare uma segunda partição, dispare novamente e confirme que a primeira saída não mudou:

```text
docker compose exec airflow python -m lab_data seed --partition 2025-01-03
```

**CMD**

```bat
docker compose exec airflow airflow dags trigger fia_pedidos_fundamentos --conf "{\"partition\":\"2025-01-03\"}"
```

**PowerShell**

```powershell
docker --% compose exec airflow airflow dags trigger fia_pedidos_fundamentos --conf "{\"partition\":\"2025-01-03\"}"
```

**Bash/Zsh**

```bash
docker compose exec airflow airflow dags trigger fia_pedidos_fundamentos --conf '{"partition":"2025-01-03"}'
```

Após o sucesso.

```text
docker compose exec airflow python -m lab_data resumo gold --partition 2025-01-03
docker compose exec airflow python -m lab_data resumo gold --partition 2025-01-02
```

## 3. Incidente, Connection e sensor · 15 min

**Objetivo.** Relacionar a Connection do sensor, os logs, o XCom e as linhas duplicadas às causas do incidente.

```text
docker compose exec airflow python -m lab_data seed --reset-marker --partition 2025-01-04
docker compose exec airflow airflow connections get fs_fia
```

**CMD**

```bat
copy /Y "solucoes\03_incidente.py" "dags"
```

**PowerShell**

```powershell
Copy-Item "solucoes\03_incidente.py" -Destination "dags" -Force
```

**Bash/Zsh**

```bash
cp solucoes/03_incidente.py dags/
```

`fs_fia` vem da variável `AIRFLOW_CONN_FS_FIA`. O `FileSensor` usa essa Connection para encontrar o marcador. Aguarde `fia_pedidos_incidente` aparecer, despause a DAG e dispare com `{"partition":"2025-01-04"}`. Na **Grid**, observe `esperar_fornecedor` em `running`. Publique o marcador antes dos 180 segundos de timeout.

```text
docker compose exec airflow python -m lab_data ready --partition 2025-01-04
```

Depois do sucesso, examine logs e o XCom de `extrair_tudo`, que contém os **2.000 registros**. Use o ID retornado em `dags list-runs` para consultar os estados das tasks. Rode o resumo antes e depois de **Clear** em `carregar`.

```text
docker compose exec airflow airflow dags list-runs fia_pedidos_incidente
```

Troque `COLE_O_RUN_ID` pelo identificador da execução.

**CMD**

```bat
set "RUN_ID=COLE_O_RUN_ID"
docker compose exec airflow airflow tasks states-for-dag-run fia_pedidos_incidente "%RUN_ID%"
```

**PowerShell**

```powershell
$RunId = "COLE_O_RUN_ID"
docker compose exec airflow airflow tasks states-for-dag-run fia_pedidos_incidente "$RunId"
```

**Bash/Zsh**

```bash
RUN_ID=COLE_O_RUN_ID
docker compose exec airflow airflow tasks states-for-dag-run fia_pedidos_incidente "$RUN_ID"
```

```text
docker compose exec airflow python -m lab_data resumo gold_bad --partition 2025-01-04
```

**Evidência esperada.** A task espera em `running` e o XCom carrega os registros. Em uma partição limpa, a saída cresce de **2.000 para 4.000 linhas** após a republicação. Se houver dados de uma turma anterior, compare o acréscimo de 2.000 linhas entre as duas medições.

## 4. Refatoração, deferral e publicação atômica · 15 min

**Objetivo.** Confirmar que a espera libera um slot de execução, que o XCom contém referências pequenas e que reprocessar não duplica o CSV.

```text
docker compose exec airflow python -m lab_data seed --reset-marker --partition 2025-01-04
```

**CMD**

```bat
copy /Y "solucoes\04_refatorada.py" "dags"
```

**PowerShell**

```powershell
Copy-Item "solucoes\04_refatorada.py" -Destination "dags" -Force
```

**Bash/Zsh**

```bash
cp solucoes/04_refatorada.py dags/
```

```text
docker compose exec airflow bash -c "time python /opt/airflow/dags/04_refatorada.py"
```

1. Compare os tempos locais de [03_incidente.py](solucoes/03_incidente.py) e [04_refatorada.py](solucoes/04_refatorada.py). Encontre a mudança que evita o I/O de catálogo no parsing. Para medir as duas versões, execute também `docker compose exec airflow bash -c "time python /opt/airflow/dags/03_incidente.py"`.
2. Despause `fia_pedidos_refatorada` e dispare com `{"partition":"2025-01-04"}`. Observe `esperar_fornecedor` em `deferred`. O Triggerer monitora a condição até a task retomar. Se o marcador já estiver presente quando o sensor começar, ele pode concluir imediatamente.
3. Execute `docker compose exec airflow python -m lab_data ready --partition 2025-01-04` dentro dos **180 segundos**. Após o sucesso, compare os XComs de `descobrir` e `validar_publicar` com o payload anterior.
4. Rode o resumo, aplique **Clear** em `validar_publicar` e rode o resumo após o novo sucesso. O CSV temporário é gravado no mesmo diretório e publicado com `os.replace`, que substitui o arquivo da partição.

```text
docker compose exec airflow python -m lab_data resumo gold_fixed --partition 2025-01-04
```

**Evidência esperada.** `gold_fixed` mantém **2.000 registros**, **200.100.000 centavos** e o mesmo hash. Compare sua saída com `gold_bad`, que fica disponível para a discussão.

## 5. Retry automático após uma falha transitória · 10 min

A API do fornecedor simula uma indisponibilidade na primeira consulta de cada execução. Carregue [05_retry_automatico.py](solucoes/05_retry_automatico.py) e aguarde `fia_retry_automatico` aparecer antes de disparar.

**CMD**

```bat
copy /Y "solucoes\05_retry_automatico.py" "dags"
```

**PowerShell**

```powershell
Copy-Item "solucoes\05_retry_automatico.py" -Destination "dags" -Force
```

**Bash/Zsh**

```bash
cp solucoes/05_retry_automatico.py dags/
```

Após a DAG aparecer.

```text
docker compose exec airflow airflow dags unpause fia_retry_automatico
```

**CMD**

```bat
docker compose exec airflow airflow dags trigger fia_retry_automatico --conf "{\"partition\":\"2025-01-05\"}"
```

**PowerShell**

```powershell
docker --% compose exec airflow airflow dags trigger fia_retry_automatico --conf "{\"partition\":\"2025-01-05\"}"
```

**Bash/Zsh**

```bash
docker compose exec airflow airflow dags trigger fia_retry_automatico --conf '{"partition":"2025-01-05"}'
```

1. Abra a execução na **Grid**. Em `consultar_fornecedor`, encontre o HTTP 503 no log da primeira tentativa e observe `up_for_retry`. A segunda tentativa começa automaticamente depois do intervalo de 20 segundos.
2. Compare a tentativa e o `run_id` nos dois logs. Depois do sucesso, confira a saída e compare com os logs do servidor HTTP.

```text
docker compose exec airflow python -m lab_data resumo gold_retry --partition 2025-01-05
docker compose logs --tail=30 api
```

**Evidência.** A mesma execução passa de uma primeira tentativa com erro para uma segunda tentativa bem-sucedida. O arquivo final deve ter 3 pedidos e 600 centavos. Explique como esse caso difere do **Clear** da atividade anterior.

## 6. Backfill e janelas históricas · 10 min

[06_backfill.py](solucoes/06_backfill.py) usa `CronDataIntervalTimetable` em UTC com duas janelas históricas. A chave da saída vem de `data_interval_start`. O backfill cria execuções por janela, enquanto **Clear** reexecuta instâncias selecionadas de uma execução existente.

```text
docker compose exec airflow python -m lab_data seed --partition 2025-01-02
docker compose exec airflow python -m lab_data seed --partition 2025-01-03
```

**CMD**

```bat
copy /Y "solucoes\06_backfill.py" "dags"
```

**PowerShell**

```powershell
Copy-Item "solucoes\06_backfill.py" -Destination "dags" -Force
```

**Bash/Zsh**

```bash
cp solucoes/06_backfill.py dags/
```

Aguarde `fia_pedidos_backfill` aparecer antes de executar:

```text
docker compose exec airflow airflow dags unpause fia_pedidos_backfill
docker compose exec airflow airflow backfill create --dag-id fia_pedidos_backfill --from-date 2025-01-02T00:00:00+00:00 --to-date 2025-01-03T00:00:00+00:00 --reprocess-behavior failed --max-active-runs 1
```

Após o sucesso das duas janelas.

```text
docker compose exec airflow python -m lab_data resumo gold_backfill --partition 2025-01-02
docker compose exec airflow python -m lab_data resumo gold_backfill --partition 2025-01-03
```

Confira duas execuções diárias e dois arquivos de saída, cada um com três registros. O backfill exige uma DAG com agenda temporal. Para consultar as opções da versão instalada, rode `docker compose exec airflow airflow backfill create --help`. [Airflow 3.0.6 Quick Start](https://airflow.apache.org/docs/apache-airflow/3.0.6/start.html)

## 7. Falha silenciosa no fechamento · 10 min

O time financeiro recebe um lote de liquidações. A publicação anterior do backfill fornece a lista de pedidos esperados por janela. O lote mais recente chega com cabeçalho válido, IDs únicos e valores positivos. O painel financeiro fecha abaixo do esperado, apesar de a execução aparecer em verde.

1. Carregue a DAG e simule a entrega parcial do provedor.

**CMD**

```bat
copy /Y "solucoes\07_conciliacao.py" "dags"
```

**PowerShell**

```powershell
Copy-Item "solucoes\07_conciliacao.py" -Destination "dags" -Force
```

**Bash/Zsh**

```bash
cp solucoes/07_conciliacao.py dags/
```

```text
docker compose exec airflow python -m lab_data liquidacoes parcial --partition 2025-01-03
```

2. Aguarde `fia_conciliacao` aparecer, despause e dispare em modo de demonstração.

```text
docker compose exec airflow airflow dags unpause fia_conciliacao
```

**CMD**

```bat
docker compose exec airflow airflow dags trigger fia_conciliacao --conf "{\"partition\":\"2025-01-03\",\"validar\":false}"
```

**PowerShell**

```powershell
docker --% compose exec airflow airflow dags trigger fia_conciliacao --conf "{\"partition\":\"2025-01-03\",\"validar\":false}"
```

**Bash/Zsh**

```bash
docker compose exec airflow airflow dags trigger fia_conciliacao --conf '{"partition":"2025-01-03","validar":false}'
```

3. Depois do `success`, compare os dois arquivos e leia os logs de `publicar_fechamento`.

```text
docker compose exec airflow python -m lab_data resumo gold_backfill --partition 2025-01-03
docker compose exec airflow python -m lab_data resumo gold_conciliado --partition 2025-01-03
```

**Checkpoint.** Os pedidos esperados totalizam 3 registros e 600 centavos. O fechamento publicado tem 2 registros e 300 centavos. Qual ID ficou de fora? Registre a diferença e o hash do fechamento incompleto. A ausência de linhas passa pela validação de formato do CSV.

## 8. Trava de qualidade e recuperação · 10 min

1. Dispare de novo para a mesma partição, com o lote parcial ainda presente. A trava vem habilitada por padrão.

**CMD**

```bat
docker compose exec airflow airflow dags trigger fia_conciliacao --conf "{\"partition\":\"2025-01-03\"}"
```

**PowerShell**

```powershell
docker --% compose exec airflow airflow dags trigger fia_conciliacao --conf "{\"partition\":\"2025-01-03\"}"
```

**Bash/Zsh**

```bash
docker compose exec airflow airflow dags trigger fia_conciliacao --conf '{"partition":"2025-01-03"}'
```

2. Confirme `failed` em **Grid** ou com `docker compose exec airflow airflow dags list-runs fia_conciliacao`. No log, encontre o pedido faltante e a mensagem de bloqueio. Rode o resumo de `gold_conciliado` e confirme que o hash da saída anterior ficou igual. O arquivo anterior segue no volume, mas ainda está incompleto. Mantenha o painel suspenso até a correção do lote e a conferência dos totais.
3. Simule a correção pelo provedor. Na execução protegida que falhou, aplique **Clear** somente em `publicar_fechamento`. Confira a nova tentativa em **Grid**.

```text
docker compose exec airflow python -m lab_data liquidacoes completo --partition 2025-01-03
```

Após Clear e sucesso da nova tentativa.

```text
docker compose exec airflow python -m lab_data resumo gold_conciliado --partition 2025-01-03
```

**Checkpoint.** A mesma execução passa a `success`; o resultado corrigido tem 3 registros, soma 600 centavos e coincide com o hash da referência recuperada pelo backfill. O código compara IDs e valores por pedido para detectar também lotes com contagem correta e valores incorretos. Se sobrar tempo, gere `liquidacoes valor-incorreto` para testar uma diferença de um centavo e localizá-la nos logs. Restaure o lote completo depois da demonstração.

## 9. Carga da API de pedidos para MySQL · 20 min

Carregue [08_api_mysql.py](solucoes/08_api_mysql.py). A DAG consulta a mesma API do exercício de retry. A task `extrair_api` valida a resposta e grava um CSV intermediário. Ela envia a partição e o caminho à task `carregar_mysql`, que usa a Connection `mysql_fia` para conectar ao banco `marketplace`. As credenciais de demonstração vêm do Compose.

**CMD**

```bat
copy /Y "solucoes\08_api_mysql.py" "dags"
```

**PowerShell**

```powershell
Copy-Item "solucoes\08_api_mysql.py" -Destination "dags" -Force
```

**Bash/Zsh**

```bash
cp solucoes/08_api_mysql.py dags/
```

Após a DAG aparecer.

```text
docker compose exec airflow airflow dags unpause fia_api_mysql
```

**CMD**

```bat
docker compose exec airflow airflow dags trigger fia_api_mysql --conf "{\"partition\":\"2025-01-05\"}"
```

**PowerShell**

```powershell
docker --% compose exec airflow airflow dags trigger fia_api_mysql --conf "{\"partition\":\"2025-01-05\"}"
```

**Bash/Zsh**

```bash
docker compose exec airflow airflow dags trigger fia_api_mysql --conf '{"partition":"2025-01-05"}'
```

1. Em **Grid**, confirme o sucesso das duas tasks. Nos logs, compare quantos pedidos foram extraídos e gravados. Confira o retorno de `extrair_api` no XCom e identifique os dois campos.
2. Execute a consulta abaixo. Quando solicitado, digite a senha do usuário `aluno`, definida em `MYSQL_PASSWORD` no `compose.yaml`. Repita o disparo para a mesma partição e compare os resultados depois de cada sucesso.

```text
docker compose exec mysql mysql -u aluno -p marketplace -e "SELECT partition_date, COUNT(*) AS pedidos, SUM(amount_cents) AS centavos FROM pedidos GROUP BY partition_date ORDER BY partition_date;"
```

3. Dispare com `{"partition":"2025-01-06"}` e rode a mesma consulta. Confirme que cada partição tem 3 pedidos e 600 centavos. No código, localize a transação e a chave primária composta. Explique o que aconteceria se a inserção falhasse após o `DELETE`.

**Evidência.** Repetir a carga de uma data preserva os totais dessa data e os pedidos das outras partições.

## Extensões opcionais

**CMD**

```bat
copy /Y "solucoes\extra_mapping_e_assets.py" "dags"
```

**PowerShell**

```powershell
Copy-Item "solucoes\extra_mapping_e_assets.py" -Destination "dags" -Force
```

**Bash/Zsh**

```bash
cp solucoes/extra_mapping_e_assets.py dags/
```

### Dynamic Task Mapping

Na UI, despause e dispare `fia_mapping`. A task `descobrir_regioes` retorna SP, RJ e MG. O `.expand()` em [extra_mapping_e_assets.py](solucoes/extra_mapping_e_assets.py) cria três instâncias de `processar`. A configuração limita essa task a duas instâncias simultâneas. As tasks são curtas e podem passar rapidamente pela grade. Use os índices e os logs para confirmar as três execuções.

### Consumo por Asset

Despause `fia_consumidor_asset` e dispare uma nova execução de `fia_pedidos_refatorada` para `2025-01-04`. Mantenha `_READY` presente ou libere-o com `lab_data ready --partition 2025-01-04`. Após a publicação, localize o evento do Asset `fia://marketplace/pedidos_gold` e abra a execução agendada de `fia_consumidor_asset`. O log de `inspecionar_eventos` deve mostrar a partição e a contagem lidas do CSV referenciado pelo evento.

## Desafio para casa

Depois da aula, reproduza o incidente e a recuperação no seu ambiente local. Você pode fazer o desafio individualmente.

- Inclua uma captura do **Graph**, os estados ou logs dos sensores e os resumos antes e depois da republicação.
- Para cada um dos quatro problemas do incidente, registre o sintoma, a causa, a evidência e a correção.
- Compare o fechamento incompleto com a saída recuperada e inclua o log que mostra o bloqueio da publicação.
- Proponha uma medida de prevenção para a equipe.

A avaliação considera dependências da DAG (2 pontos), partições e contexto (2), idempotência demonstrada (2), diagnóstico e correções (3) e clareza das evidências (1).

## Testes e cobertura

A suíte usa o padrão **AAA**. Em **Arrange**, prepare os dados e o ambiente. Em **Act**, execute a operação. Em **Assert**, verifique o resultado, como o estado da task, o erro devolvido ou os dados persistidos após a falha.

A suíte verifica as DAGs e os utilitários com arquivos temporários e uma API HTTP local. Entre os cenários estão erro de importação, fornecedor indisponível, resposta para a data errada, lote vazio, duplicação, repetição idempotente e fechamento divergente. As duas verificações de integração executam o retry no Airflow e provocam uma falha de inserção no MySQL para conferir se o rollback preserva os pedidos de ambas as partições.

Execute a suíte completa em um projeto Compose separado. As verificações de integração gravam dados de teste no ambiente descartável. Use uma porta livre se `18086` estiver ocupada.

**CMD**

```bat
set "AIRFLOW_PORT=18086"
docker compose -p fia-cobertura up -d --build --wait
```

**PowerShell**

```powershell
$env:AIRFLOW_PORT = "18086"
docker compose -p fia-cobertura up -d --build --wait
```

**Bash/Zsh**

```bash
AIRFLOW_PORT=18086 docker compose -p fia-cobertura up -d --build --wait
```

```text
docker compose -p fia-cobertura exec -T -e FIA_TEST_INTEGRACAO=1 airflow python -m coverage run -m unittest discover -s /opt/airflow/tests -v
docker compose -p fia-cobertura exec -T airflow sh -c "python -m coverage report dags/*.py lab/*.py solucoes/*.py"
```

O relatório inclui as soluções mesmo quando ainda estão fora de `dags/`. A configuração em `pyproject.toml` mede instruções e ramificações e falha se a cobertura combinada ficar abaixo de 90%. A lista de linhas ausentes ajuda a localizar caminhos sem teste. As execuções de integração verificam o comportamento das tasks. O relatório de cobertura conta o código exercitado dentro do processo monitorado.

Ao terminar, apague somente o projeto descartável criado para a medição.

```text
docker compose -p fia-cobertura down -v
```

Se quiser voltar à porta padrão no mesmo terminal, rode `set "AIRFLOW_PORT="` no CMD ou `Remove-Item Env:AIRFLOW_PORT` no PowerShell. No exemplo Bash/Zsh, a variável vale apenas para o comando de inicialização.

## Observabilidade e diagnóstico

`docker compose ps` mostra a saúde dos três serviços. O Airflow verifica metastore, Scheduler, DAG Processor e Triggerer. A API responde a `/health` e o MySQL executa `SELECT 1` com o usuário do laboratório. Esses checks observam disponibilidade. Os logs, estados de tasks e consultas de contagem e total mostram o resultado de cada etapa.

```text
docker compose ps
docker compose logs --tail=50 airflow api mysql
docker compose exec airflow python -m lab_data health
```

- **Docker inacessível.** Confirme que o Docker está em execução e que `docker info` mostra a seção do servidor. No Windows, abra o Docker Desktop e confirme que `docker info` mostra o servidor no terminal escolhido. Se estiver usando Bash via WSL2, confira também a integração com sua distribuição.
- **Porta ocupada.** Use os comandos de [troca de porta](#troca-de-porta) abaixo.
- **DAG ausente.** Confirme a cópia para `dags/`, aguarde a atualização e rode `docker compose exec airflow airflow dags list-import-errors`.
- **Contêiner sem saúde ou sensor parado.** Use `docker compose ps` e `docker compose logs --tail=100 airflow`. Verifique o Triggerer e se o marcador foi criado para a partição disparada. Use `docker compose exec airflow python -m lab_data health` para verificar a saúde dos componentes. Para repetir a espera depois de um timeout, use `seed --reset-marker` e dispare outra execução.
- **Exportar CSV.** Rode `docker compose cp airflow:/opt/airflow/lab_data/gold/2025-01-02/pedidos.csv ./pedidos-gold.csv`. Ajuste a camada e a partição para as outras saídas.
- **Pausar o laboratório.** Use `docker compose down`. Os volumes preservam dados, histórico e senha. Para apagar os dados e o histórico e gerar uma nova senha, use `docker compose down -v`. Mantenha uma cópia dos arquivos que editou antes de voltar à versão original da atividade.

### Troca de porta

**CMD**
```bat
set "AIRFLOW_PORT=8081"
docker compose up -d --wait
```

**PowerShell**
```powershell
$env:AIRFLOW_PORT = "8081"
docker compose up -d --wait
```

**Bash/Zsh**
```bash
AIRFLOW_PORT=8081 docker compose up -d --wait
```

Abra [http://localhost:8081](http://localhost:8081).

Se a porta ocupada for a da API, use os mesmos exemplos trocando `AIRFLOW_PORT=8081` por `API_PORT=8001` ou, no PowerShell, `$env:AIRFLOW_PORT = "8081"` por `$env:API_PORT = "8001"`. Depois abra [http://localhost:8001](http://localhost:8001).

## Gabarito das atividades

Consulte estas respostas depois de registrar suas próprias evidências. Quando comparar hashes, use a mesma partição e guarde o resultado antes de cada tentativa.

### 1. Erro de importação e teste pela CLI

**Arquivo** `01_erro_de_importacao.py`. A função registra a dependência entre as tasks chamando `validar(pedido_extraido)`, mas a variável definida se chama `pedidos_extraidos`. O Python gera um `NameError` durante a construção da DAG. Por isso, antes da correção, o arquivo aparece em **DAG Import Errors** e o ID `fia_dag_com_erro` fica fora da lista de DAGs registradas. Corrija para `validar(pedidos_extraidos)` e aguarde a próxima importação. O erro deve desaparecer e o ID deve entrar na lista.

O comando `airflow dags test fia_pedidos_fundamentos` executa o arquivo `02_fundamentos.py` pela CLI. Com os dados da partição preparada, as três tasks concluem com sucesso. A suíte automatizada também verifica o grafo e reproduz falhas de dados e de processamento.

### 2. TaskFlow, partições e idempotência

**Arquivo** `02_fundamentos.py`. A task `extrair` retorna a partição e o caminho da entrada. `transformar` normaliza os pedidos e grava um arquivo intermediário. `publicar` grava o CSV final. As referências passadas entre as tasks definem as dependências do Graph.

A saída de `2025-01-02` tem **3 pedidos e 600 centavos**. Aplicar **Clear** à task `publicar` reexecuta a mesma publicação. Com a mesma entrada, o número de linhas, o total e o SHA-256 permanecem iguais. A execução de `2025-01-03` cria um arquivo em outro diretório e preserva a saída de `2025-01-02`.

### 3. Diagnóstico do incidente

**Arquivo** `03_incidente.py`. O sintoma inicial é um pipeline lento, com espera pelo fornecedor e duplicação após reexecução.

| Evidência | Causa no código |
| --- | --- |
| Importar o arquivo inclui cerca de 3 segundos de espera deliberada. | O `sleep` e a leitura do catálogo ocorrem no corpo do módulo, a cada importação. |
| O sensor fica em `running` até a criação de `_READY`. | O `FileSensor` usa modo `poke` e ocupa um slot durante a espera. A Connection `fs_fia` informa o caminho-base. |
| O retorno de `extrair_tudo` contém 2.000 pedidos no XCom. | A task passa a lista inteira à carga. |
| Em uma partição limpa, a carga passa de 2.000 para 4.000 linhas após **Clear**. | `carregar` abre o CSV em modo de anexação. Cada republicação acrescenta 2.000 linhas. |

### 4. Refatoração e espera no Triggerer

**Arquivo** `04_refatorada.py`. A leitura do catálogo foi removida do parsing. O sensor pode ficar em `deferred` enquanto o Triggerer verifica o marcador. O XCom passa partição e caminho, e a publicação grava um arquivo temporário antes de substituir o destino com `os.replace`.

A saída em `gold_fixed` tem **2.000 pedidos e 200.100.000 centavos**. Após **Clear** em `validar_publicar`, a contagem, o total e o hash permanecem iguais. O arquivo duplicado do exercício anterior permanece disponível em `gold_bad` para comparação.

### 5. Retry automático

**Arquivos** `05_retry_automatico.py`, `api_pedidos.py` e `pedidos_api.py`. A primeira tentativa solicita um HTTP 503 de forma controlada. A exceção leva a task a `up_for_retry`. O Airflow agenda outra tentativa no mesmo `run_id`. Ela consulta a API sem a simulação, recebe HTTP 200 e publica 3 pedidos e 600 centavos. A publicação vem depois de a chamada HTTP e a validação concluírem.

### 6. Backfill por janela

**Arquivo** `06_backfill.py`. A DAG tem uma agenda diária em UTC. O backfill cria duas execuções, para as janelas de **2 a 3 de janeiro** e de **3 a 4 de janeiro de 2025**. A task usa o início de cada intervalo para definir a partição. Os dois arquivos em `gold_backfill` têm **3 pedidos e 600 centavos** cada. A partição de 3 de janeiro serve de referência para a conciliação.

### 7. Falha silenciosa no fechamento

**Arquivo** `07_conciliacao.py`. `lab_data liquidacoes parcial` entrega apenas `P0001` e `P0002`. O CSV passa pela validação de formato. Com `"validar":false`, a task registra a divergência no log e ainda publica o lote. A execução termina em `success`, mas o arquivo tem **2 pedidos e 300 centavos**. A referência tem **3 pedidos e 600 centavos**. Falta o pedido `P0003`, no valor de 300 centavos.

### 8. Trava de qualidade e recuperação

**Arquivo** `07_conciliacao.py`. Com a trava padrão, a mesma entrada parcial resulta em `failed`. O log identifica `P0003` como faltante e a task lança `AirflowFailException` antes de gravar. O hash do arquivo publicado na atividade 7 permanece igual, o que comprova que a tentativa rejeitada deixou a saída anterior intacta. Essa saída ainda é incompleta.

Quando `lab_data liquidacoes completo` corrige o lote, **Clear** em `publicar_fechamento` reexecuta a task da execução que falhou. O mesmo `run_id` chega a `success`. O fechamento passa a **3 pedidos e 600 centavos**, com o mesmo hash da referência. No cenário opcional `valor-incorreto`, o lote tem três pedidos e 599 centavos. A trava identifica a divergência no valor de `P0003` e bloqueia a publicação.

### 9. API e MySQL

**Arquivos** `08_api_mysql.py`, `api_pedidos.py` e `pedidos_api.py`. A API devolve três pedidos por data. A extração grava o lote e passa apenas `partition` e `path` via XCom. A carga usa a Connection do Airflow e abre uma transação para substituir os pedidos da partição. Se a inserção falhar antes do commit, o encerramento da conexão desfaz as alterações da transação. A chave `(partition_date, order_id)` impede duplicação dentro da partição e permite que o mesmo ID exista em datas distintas. A consulta mostra três pedidos e 600 centavos por data, mesmo depois de repetir a carga.

### Extensões opcionais

**Arquivo** `extra_mapping_e_assets.py`. Em `fia_mapping`, `.expand()` cria três instâncias de `processar`, uma para SP, uma para RJ e uma para MG. A configuração limita a duas instâncias simultâneas dessa task. Em `fia_consumidor_asset`, o evento publicado por `04_refatorada.py` agenda o consumidor. O log de `inspecionar_eventos` indica a partição publicada e a contagem lida.

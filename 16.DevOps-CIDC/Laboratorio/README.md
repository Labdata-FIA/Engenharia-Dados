# Lab CI/CD com GitHub Actions

> **As configurações deste laboratório são apenas para desenvolvimento local e estudos.**

A aplicação é propositalmente pequena: uma API com **um único endpoint** que consulta um arquivo de vendas. Ela é só o objeto do lab. O foco está em **como as mudanças nela são testadas, revisadas e entregues**.

```mermaid
flowchart LR
  A[Branch com a mudança] --> B[Pull request]
  B --> C[CI: lint e testes]
  C -->|tudo verde| D[Merge na main]
  D --> E[CD: build da imagem]
  E --> F[Staging + smoke test]
  F --> G{Aprovação}
  G --> H[Produção]
```

## Roteiro

1. Conhecer a aplicação e os testes
2. Integração contínua (CI)
3. Proteger a branch `main`
4. Dois erros barrados no pull request
5. Entrega contínua (CD) com aprovação
6. Uma mudança de ponta a ponta

Anexo: como abrir um pull request do zero

### Pré-requisitos

* Conta no GitHub (o plano gratuito basta)
* Conhecer os comandos básicos do Git vistos no Lab 1: `add`, `commit` e `push`

Não é preciso instalar nada: usaremos o **GitHub Codespaces**, um computador na nuvem com VS Code, Python, Git e Docker prontos.

---

## Conceitos antes de começar

**Integração contínua (CI, de Continuous Integration).** Toda mudança de código é verificada automaticamente assim que é enviada: o código é analisado e os testes rodam. O objetivo é descobrir um erro minutos depois de ele ser criado, e não semanas depois, em produção.

**Entrega contínua (CD, de Continuous Delivery).** Depois que a mudança é aprovada pelo CI, ela é empacotada e levada automaticamente até a porta da produção. A publicação final depende de uma pessoa aprovar.

**Implantação contínua (Continuous Deployment).** Igual à entrega contínua, mas sem a aprovação humana: tudo que passa nas verificações vai direto para produção. A sigla CD é usada para as duas.

**Pipeline.** A sequência de etapas automáticas que uma mudança percorre, como no desenho acima. Se uma etapa falha, as seguintes não rodam.

**GitHub Actions.** O serviço do GitHub que executa os pipelines. Os termos que vamos usar:

| Termo | O que é |
|---|---|
| **Workflow** | Um pipeline, descrito em um arquivo YAML na pasta `.github/workflows/` |
| **Evento** | O que dispara o workflow, por exemplo um push ou um pull request |
| **Job** | Um bloco de trabalho dentro do workflow. Jobs rodam em paralelo, a não ser que um dependa do outro |
| **Step** | Um passo dentro do job: um comando ou uma *action* pronta |
| **Action** | Um passo reutilizável, publicado por alguém, como `actions/checkout`, que baixa o código |
| **Runner** | A máquina virtual que executa o job. Cada job recebe uma máquina nova e limpa |

---

## Parte 1: conhecer a aplicação e os testes

### 1.1 Crie o repositório e o Codespace

1. No GitHub, clique em **New repository**.
2. Nome: `lab-cicd-dados`.
3. Visibilidade: **Public**. No plano gratuito, a aprovação de deploy da Parte 5 só funciona em repositório público.
4. Marque **Add a README file** e clique em **Create repository**.
5. Na página do repositório, clique em **Code > Codespaces > Create codespace on main**.

Em cerca de um minuto abre um VS Code no navegador, já com o seu repositório.

### 1.2 Copie o projeto

No terminal do Codespace (parte de baixo da tela):

```bash
git clone --depth 1 https://github.com/Labdata-FIA/Engenharia-Dados.git /tmp/fia
cp -r "/tmp/fia/16.DevOps-CIDC/Laboratorio/projeto/." .
ls -a
```

| Caminho | O que é |
|---|---|
| `app/main.py` | A API inteira, com cerca de 30 linhas |
| `dados/vendas.csv` | Os dados de vendas que a API consulta |
| `tests/test_api.py` | Testes do código da API |
| `tests/test_dados.py` | Testes dos dados |
| `tests/vendas_teste.csv` | Dados pequenos e fixos, usados só pelos testes da API |
| `requirements.txt` | Bibliotecas que a aplicação precisa para rodar |
| `requirements-dev.txt` | Bibliotecas extras para desenvolver: testes e lint |
| `pyproject.toml` | Configuração do pytest e do ruff |
| `Dockerfile` | A receita para empacotar a API em uma imagem |

### 1.3 Entenda a API

Abra `app/main.py`. Ele tem uma única rota:

```
GET /vendas/{pais}
```

A rota usa o **DuckDB**, um banco de dados analítico que roda dentro do próprio Python, para ler `dados/vendas.csv` com SQL e somar as vendas do país pedido. Se o país não tiver vendas, ela responde com o código HTTP **404** (não encontrado).

Instale as dependências e suba a API:

```bash
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

O Codespace mostra um aviso para abrir a porta 8000. Abra e acrescente ao endereço:

* `/vendas/Brasil`: deve responder `{"pais":"Brasil","pedidos":4,"receita":2980.0}`
* `/vendas/Marte`: deve responder 404
* `/docs`: página de documentação criada automaticamente pelo FastAPI, onde dá para testar a rota

Encerre a API com `Ctrl+C`.

### 1.4 Entenda o lint

```bash
ruff check .
```

**Conceito: lint.** Um *linter* lê o código sem executá-lo e aponta erros prováveis e desvios de padrão: um `import` que não é usado, uma variável que não existe, imports fora de ordem, linhas longas demais. O `ruff` é o linter que usamos; as regras ativas estão no `pyproject.toml`. Ele é rápido e barato, por isso costuma ser a primeira verificação de um pipeline.

Para ver o lint funcionando, acrescente `import sys` na primeira linha de `app/main.py` e rode `ruff check .` de novo. Depois apague a linha.

### 1.5 Entenda os testes

```bash
pytest -v
```

Os cinco testes devem passar (`PASSED`).

**Conceito: teste automatizado.** É um código que executa outro código e confere o resultado com um valor esperado, usando `assert`. O `pytest` procura arquivos `test_*.py` na pasta `tests/`, executa cada função que começa com `test_` e informa quais passaram e quais falharam.

Este projeto tem dois tipos de teste, e a diferença entre eles é importante:

| | `test_api.py` | `test_dados.py` |
|---|---|---|
| O que verifica | O **código**: a API calcula certo? | Os **dados**: o arquivo real cumpre as regras? |
| Quais dados usa | `tests/vendas_teste.csv`, pequeno e fixo | `dados/vendas.csv`, o arquivo real |
| Exemplo | Brasil deve dar 2 × 50 + 1 × 30 = 130 | Nenhuma quantidade pode ser zero ou negativa |
| Pega erros de quem | De quem programa | De quem envia os dados |

Os testes da API usam um arquivo próprio porque os dados reais mudam a cada carga. Se o teste dependesse deles, o valor esperado teria de ser alterado toda vez. Com dados fixos, o único motivo para o teste falhar é o código ter mudado.

Abra os dois arquivos de teste e leia: cada um tem poucas linhas.

### 1.6 Envie para o GitHub

```bash
git add .
git commit -m "Adiciona API de vendas"
git push
```

> **Na sua máquina, em vez do Codespace?** Você precisa de Python 3.11 ou mais recente e Git. Crie e ative um ambiente virtual antes do `pip install`:
>
> | Sistema | Comandos |
> |---|---|
> | macOS ou Linux | `python3 -m venv .venv` e `source .venv/bin/activate` |
> | Windows (PowerShell) | `py -m venv .venv` e `.venv\Scripts\Activate.ps1` |
>
> Rode tudo a partir da pasta do repositório, onde estão `app/` e `tests/`.

---

## Parte 2: integração contínua

Agora o GitHub vai rodar o lint e os testes sozinho, a cada mudança.

### 2.1 Crie o workflow de CI

No Codespace, crie a pasta `.github/workflows/` e, dentro dela, o arquivo `ci.yml`:

```yaml
name: CI

# Quando rodar: em todo pull request e em todo push na main
on:
  pull_request:
  push:
    branches: [main]

# O workflow só precisa ler o código
permissions:
  contents: read

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.13"
      - run: pip install -r requirements-dev.txt
      - run: ruff check .

  testes:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.13"
      - run: pip install -r requirements-dev.txt
      - run: pytest -v
```

Lendo o arquivo de cima para baixo:

* **`on`:** o workflow roda em todo pull request e em todo push na `main`.
* **`permissions`:** o workflow recebe só permissão de leitura. É o princípio do menor privilégio: dar apenas o acesso necessário.
* **`jobs`:** dois jobs, `lint` e `testes`. Sem `needs` entre eles, rodam ao mesmo tempo em máquinas diferentes.
* **`runs-on: ubuntu-latest`:** cada job roda em uma máquina Linux nova.
* **`steps`:** como a máquina começa vazia, cada job precisa baixar o código (`checkout`), instalar o Python (`setup-python`), instalar as dependências e só então rodar o comando.

> **Atenção à indentação.** Em YAML, os espaços no início da linha definem a estrutura. Use espaços, nunca tab.

### 2.2 Envie e acompanhe

```bash
git add .
git commit -m "Adiciona CI"
git push
```

Abra a aba **Actions** do repositório. Clique na execução **CI** e depois em cada job para ver o log de cada passo. Espere os dois ficarem verdes.

Os jobs precisam ter rodado ao menos uma vez para aparecer na próxima parte.

---

## Parte 3: proteger a branch `main`

### Conceitos

**Branch.** Uma linha de desenvolvimento separada. A `main` representa o código oficial. Mudanças novas são feitas em outra branch, sem mexer na `main` até estarem prontas.

**Pull request (PR).** Um pedido para levar as mudanças de uma branch para a `main`. O PR mostra as diferenças, recebe comentários e exibe o resultado do CI. Se ainda não sabe abrir um, veja o anexo no final.

**Merge.** O ato de juntar a branch à `main`, depois que o PR é aceito.

**Status check.** O resultado de um job do CI dentro do PR: verde ou vermelho.

Até aqui o CI só *avisa*: nada impede alguém de enviar código direto para a `main`, ou de fazer o merge de um PR vermelho. Uma **regra de proteção** transforma o aviso em bloqueio.

### 3.1 Crie a regra para o Pull Request (PR)

Em **Settings > Rulesets > Rulesets**, clique em **New ruleset > New branch ruleset**:

1. **Ruleset Name:** `protege-main`
2. **Enforcement status:** Active
3. **Target branches:** Add target > Include default branch
4. Marque a opção **Require a pull request before merging**. Deixe **Required approvals** em 0
5. Marque a opção **Require status checks to pass**, clique em **Add checks** e adicione `lint` e `testes`
6. Clique em **Create**

> **Por que zero aprovações?** O GitHub não deixa ninguém aprovar o próprio PR, e aqui você trabalha sozinho. Em uma equipe, use pelo menos 1: outra pessoa revisa o código antes do merge. Essa revisão é o *code review*.

### 3.2 Teste a regra

```bash
git commit --allow-empty -m "Tentando enviar direto para a main"
git push
```

O push deve ser **rejeitado**. Desfaça esse commit local:

```bash
git reset --hard origin/main
```

A partir daqui, toda mudança chega à `main` por um pull request com o CI verde.

---

## Parte 4: dois erros barrados no pull request

Você vai introduzir dois erros de propósito e ver o pipeline barrar cada um antes de chegar à `main`.

### 4.1 Erro no código

Uma pessoa do time decidiu "simplificar" o cálculo. Crie uma branch para a mudança:

```bash
git switch -c feature/simplifica-calculo
```

Em `app/main.py`, troque `sum(quantidade * preco)` por `sum(preco)`. Salve e envie:

```bash
git add .
git commit -m "Simplifica calculo da receita"
git push -u origin feature/simplifica-calculo
```

Abra o pull request. O terminal mostra um link, ou use o botão **Compare & pull request** que aparece no repositório. O passo a passo detalhado está no anexo.

No PR, espere o CI terminar e responda:

1. Qual job falhou? Clique em **Details** ao lado dele.
2. Qual teste falhou? Qual valor ele esperava e qual recebeu?
3. O botão de merge está liberado?

Corrija na mesma branch, voltando para `sum(quantidade * preco)`:

```bash
pytest
git add .
git commit -m "Corrige calculo da receita"
git push
```

O PR roda o CI de novo sozinho. Com os dois checks verdes, em Pull requests, abra o PR e abaixo,  clique em **Merge pull request** e depois em **Confirm merge**. Atualize a sua cópia local:

```bash
git switch main
git pull
```

### 4.2 Erro nos dados

Chegaram as vendas de fevereiro. Nenhuma linha de código vai mudar, só os dados:

```bash
git switch -c dados/fevereiro
```

Acrescente estas duas linhas no **final** de `dados/vendas.csv`:

```
9,2026-02-01,Brasil,Luva,-2,80.00
8,2026-01-12,Brasil,Garrafa,4,25.00
```

```bash
git add .
git commit -m "Carrega vendas de fevereiro"
git push -u origin dados/fevereiro
```

Abra o PR. Agora o `lint` passa, os testes da API passam e o job `testes` falha. Abra o log e anote quais testes de `test_dados.py` falharam e por quê.

Quem envia o arquivo confirmou: a quantidade correta é 2, e a última linha foi enviada em duplicidade. Corrija `dados/vendas.csv`:

1. Troque `-2` por `2` na linha de id 9.
2. Apague a última linha, a de id 8 repetida.

```bash
pytest
git add .
git commit -m "Corrige vendas de fevereiro"
git push
```

Com o CI verde, faça o merge e atualize a `main`:

```bash
git switch main
git pull
```

**Para pensar:** nos dois casos o problema foi barrado **antes** de chegar à `main`. Qual teria sido o efeito se a API em produção tivesse recebido cada um desses erros?

---

## Parte 5: entrega contínua com aprovação

Até aqui o pipeline verifica a mudança. Agora ele vai empacotar e entregar.

### Conceitos

**Imagem e container.** Uma *imagem* Docker é um pacote com a aplicação, as bibliotecas e tudo de que ela precisa para rodar. Um *container* é uma imagem em execução. A mesma imagem roda igual em qualquer máquina com Docker.

**Registro de imagens.** O lugar onde as imagens ficam guardadas, como o Docker Hub do Lab 1. Aqui usamos o **GHCR** (GitHub Container Registry), o registro do próprio GitHub. Ele dispensa outra conta e outra senha.

**Tag.** O rótulo de uma versão da imagem. Cada execução do CD gera uma tag com o número da execução (`1`, `2`, `3`...). Assim sabemos exatamente qual versão está em cada lugar.

**`GITHUB_TOKEN`.** Uma credencial criada automaticamente pelo GitHub a cada execução do workflow, que expira quando ela termina. No Lab 1 você cadastrou a senha do Docker Hub como secret; aqui não é preciso cadastrar nada.

**Ambientes.** Lugares por onde a aplicação passa:

* **Staging (homologação):** cópia da produção onde a versão nova é testada antes de chegar aos usuários.
* **Produção:** o ambiente que os usuários usam de verdade.

**Smoke test.** Um teste rápido que só confere se a aplicação subiu e responde. O nome vem da eletrônica: liga o aparelho e vê se sai fumaça.

**Construir uma vez, promover várias.** A imagem é construída **uma única vez**. Staging e produção recebem **a mesma imagem**. Se o build fosse refeito para a produção, nada garantiria que o resultado seria igual ao que foi testado em staging.

**Promoção.** Em vez de construir de novo, a produção recebe a imagem já testada. Neste lab, promover significa dar à imagem aprovada a tag `producao`.

### 5.1 Crie o ambiente de produção com aprovação

Faça este passo **antes** do merge do CD. Se o workflow rodar primeiro, o GitHub cria o ambiente sozinho, sem aprovação, e a versão vai direto para produção.

1. Em **Settings > Environments**, clique em **New environment**.
2. Nome: `producao`, exatamente assim, sem acento. Clique em **Configure environment**.
3. Marque **Required reviewers**, adicione o seu usuário e clique em **Save protection rules**.
4. Deixe **Prevent self-review** desmarcado, para conseguir aprovar sozinho.

O ambiente `staging` não precisa ser criado: o GitHub o cria na primeira execução, sem aprovação.

### 5.2 Crie o workflow de CD

```bash
git switch -c feature/cd
```

Crie `.github/workflows/cd.yml`:

```yaml
name: CD

# Quando rodar: só depois que o código entra na main
on:
  push:
    branches: [main]

jobs:
  build:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      packages: write
    steps:
      - uses: actions/checkout@v7

      - uses: docker/login-action@v4
        with:
          registry: ghcr.io
          username: ${{ github.repository_owner }} 
          password: ${{ secrets.GITHUB_TOKEN }}

      - name: Build e push da imagem
        run: |
          # ${GITHUB_REPOSITORY,,} deixa o nome em minúsculas, exigência do registro
          IMAGEM="ghcr.io/${GITHUB_REPOSITORY,,}:${GITHUB_RUN_NUMBER}"
          docker build -t "$IMAGEM" .
          docker push "$IMAGEM"

  staging:
    needs: build
    runs-on: ubuntu-latest
    environment: staging
    permissions:
      packages: read
    steps:
      - uses: docker/login-action@v4
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}

      - name: Sobe a API em staging
        run: |
          IMAGEM="ghcr.io/${GITHUB_REPOSITORY,,}:${GITHUB_RUN_NUMBER}"
          docker run -d --name api -p 8000:8000 "$IMAGEM"

      - name: Smoke test
        run: |
          # Tenta por até 20 segundos, enquanto a API termina de subir
          for i in $(seq 1 10); do
            if curl -fsS http://localhost:8000/vendas/Brasil; then
              exit 0
            fi
            sleep 2
          done
          docker logs api
          exit 1

  producao:
    needs: staging
    runs-on: ubuntu-latest
    environment: producao
    permissions:
      packages: write
    steps:
      - uses: docker/login-action@v4
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}

      - name: Promove a MESMA imagem para produção
        run: |
          IMAGEM="ghcr.io/${GITHUB_REPOSITORY,,}"
          docker pull "$IMAGEM:${GITHUB_RUN_NUMBER}"
          docker tag "$IMAGEM:${GITHUB_RUN_NUMBER}" "$IMAGEM:producao"
          docker push "$IMAGEM:producao"
```

Os três jobs:

| Job | O que faz |
|---|---|
| `build` | Constrói a imagem, dá a ela a tag com o número da execução e envia ao GHCR |
| `staging` | Baixa essa imagem, sobe a API e faz o smoke test chamando `/vendas/Brasil` |
| `producao` | **Espera a aprovação**. Depois dá à mesma imagem a tag `producao` |

Pontos para observar:

* **`on: push` na `main`:** o CD só roda depois do merge, ou seja, depois que o CI aprovou a mudança.
* **`needs`:** cria a ordem build, staging, producao. Se o smoke test falhar, a produção nem é oferecida para aprovação.
* **`environment`:** liga o job a um ambiente. O `producao` tem a regra de aprovação que você criou.
* **`permissions: packages: write`:** só os jobs que publicam imagem recebem essa permissão.

### 5.3 Faça o primeiro deploy

```bash
git add .
git commit -m "Adiciona CD"
git push -u origin feature/cd
```

Abra o PR, espere o CI ficar verde e faça o merge. Na aba **Actions**, abra a execução do **CD**:

1. Acompanhe `build` e `staging`. No log do smoke test aparece a resposta da API.
2. O job `producao` fica parado com o aviso **Waiting for review**.
3. Clique em **Review deployments**, marque `producao` e clique em **Approve and deploy**.

Na página inicial do repositório, à direita, aparece **Packages** com a imagem. Clique nela para ver as tags `1` e `producao`, que apontam para a mesma imagem.

### 5.4 Rode a versão de produção

No terminal do Codespace, troque `SEU_USUARIO` pelo seu usuário do GitHub, **em minúsculas**:

```bash
docker run --rm -p 8000:8000 ghcr.io/SEU_USUARIO/lab-cicd-dados:producao
```

Abra a porta 8000 e acesse `/vendas/Brasil`. Deve responder 5 pedidos e receita de 3140.0, já com as vendas de fevereiro. Encerre com `Ctrl+C`.

**Para pensar:** com a aprovação manual, este pipeline faz entrega contínua ou implantação contínua? O que mudaria para ser o outro?

---

## Parte 6: uma mudança de ponta a ponta

O time pediu que a resposta informe a moeda. Faça a mudança percorrendo todo o caminho.

```bash
git switch main
git pull
git switch -c feature/moeda
```

1. Em `app/main.py`, acrescente `"moeda": "BRL"` ao dicionário do `return`.
2. Rode `pytest`. Um teste deve falhar. Descubra por quê e ajuste o **teste** para o novo formato da resposta.
3. Rode `pytest` e `ruff check .` até tudo passar.
4. Faça commit, push e abra o PR.
5. Com o CI verde, faça o merge.
6. Aprove o deploy no CD.
7. Rode a imagem `producao` de novo, como em 5.4, e confira se a resposta traz a moeda.

> Na primeira execução do `docker run`, o Docker guardou a imagem antiga. Antes de rodar, atualize com `docker pull ghcr.io/SEU_USUARIO/lab-cicd-dados:producao`.

**Para pensar:** quando uma mudança altera o comportamento esperado, o teste também precisa mudar. Por que é bom que o teste falhe antes de ser ajustado?

---

## Se algo der errado

| Sintoma | O que fazer |
|---|---|
| `lint` e `testes` não aparecem em **Add checks** | O CI precisa ter rodado uma vez. Confira a aba Actions e recarregue a página |
| PR parado em "Expected: waiting for status" | O nome do check no ruleset é diferente do nome do job |
| Push aceito direto na `main` | O ruleset não está **Active** ou não aponta para a branch padrão |
| Push de workflow recusado na sua máquina | O token de acesso precisa do escopo `workflow`. No Codespace ou com SSH isso não acontece |
| `ModuleNotFoundError: No module named 'app'` | Rode o comando a partir da pasta do repositório, onde estão `app/` e `tests/` |
| No Windows, `source` não é reconhecido | Use `.venv\Scripts\Activate.ps1` |
| Job `build` falha com `denied` ao enviar a imagem | Em **Settings > Actions > General > Workflow permissions**, escolha **Read and write permissions** |
| Job `producao` rodou sem pedir aprovação | O ambiente `producao` foi criado sem **Required reviewers**. Configure e faça um novo merge |
| Job `producao` parado | Ele espera a aprovação: clique em **Review deployments** |
| `docker run` pede login ou diz `unauthorized` | Confira o nome da imagem em **Packages**. Se o repositório for privado, o pacote também é |

## Ao terminar

Apague o Codespace em [github.com/codespaces](https://github.com/codespaces) para não gastar a sua cota gratuita.

---

## Anexo: como abrir um pull request do zero

Um pull request sempre parte de uma **branch** diferente da `main`. O caminho completo tem cinco passos.

### Passo 1: crie uma branch

```bash
git switch main
git pull
git switch -c feature/minha-mudanca
```

* `git pull` traz a versão mais recente da `main`, para a branch nova não nascer desatualizada.
* `git switch -c` cria a branch e já muda para ela.

Use nomes que expliquem a mudança: `feature/` para novidades, `fix/` para correções, `dados/` para cargas de dados.

### Passo 2: faça a mudança e o commit

Edite os arquivos, rode `pytest` e `ruff check .` e então:

```bash
git add .
git commit -m "Explica em poucas palavras o que mudou"
```

### Passo 3: envie a branch

```bash
git push -u origin feature/minha-mudanca
```

O `-u` liga a branch local à branch remota. Nos próximos envios dessa branch, basta `git push`.

### Passo 4: abra o pull request no GitHub

Há dois caminhos:

* **Pelo aviso:** logo depois do push, a página do repositório mostra uma faixa amarela com o botão **Compare & pull request**. Clique nele.
* **Pela aba:** em **Pull requests > New pull request**, escolha **base: `main`** e **compare: `feature/minha-mudanca`**.

Confira a direção: a **base** é para onde a mudança vai (`main`) e o **compare** é de onde ela vem (a sua branch).

Preencha:

* **Título:** o que a mudança faz, por exemplo "Adiciona moeda na resposta".
* **Descrição:** por que a mudança foi feita e como testar. Quem revisa usa esse texto.

Clique em **Create pull request**.

### Passo 5: acompanhe e faça o merge

Na página do PR:

* **Conversation:** a descrição, os comentários e, no final, o resultado dos checks do CI.
* **Commits:** os commits da branch.
* **Files changed:** as diferenças linha a linha. Verde foi acrescentado, vermelho foi removido.

Se um check falhar, corrija na **mesma branch**, faça commit e `git push`. O PR se atualiza sozinho e o CI roda de novo; não é preciso abrir outro PR.

Com tudo verde, clique em **Merge pull request** e em **Confirm merge**. Depois clique em **Delete branch**: a branch já cumpriu o papel.

Por fim, volte para a `main` atualizada no seu terminal:

```bash
git switch main
git pull
```

> **Também dá para fazer tudo pelo navegador.** Abra um arquivo no GitHub, clique no lápis (**Edit**), faça a mudança e, em **Commit changes**, escolha **Create a new branch for this commit and start a pull request**. É prático para mudanças pequenas, mas sem rodar os testes antes de enviar.

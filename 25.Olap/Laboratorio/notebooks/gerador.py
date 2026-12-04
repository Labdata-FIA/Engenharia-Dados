"""
Gerador de dados sintéticos do e-commerce "FIA Shop".

Usado pelos notebooks:
  - 01-ingestao-bronze.ipynb   -> cadastros + histórico de eventos (batch)
  - 02-producer-clickstream.ipynb -> eventos em tempo real (Kafka)

Os dados têm PROBLEMAS DE QUALIDADE propositais (é a matéria-prima da camada Silver).
Não conte para os alunos quais são: descobrir faz parte do lab. :)
"""

import json
import random
import uuid
from datetime import datetime, timedelta, timezone

SEED = 42

# --------------------------------------------------------------------------
# Listas de apoio
# --------------------------------------------------------------------------
NOMES = ["Ana", "Bruno", "Carla", "Daniel", "Eduarda", "Felipe", "Gabriela", "Henrique",
         "Isabela", "João", "Karina", "Lucas", "Mariana", "Nicolas", "Olívia", "Pedro",
         "Rafaela", "Samuel", "Tatiane", "Vinícius", "Yasmin", "Gustavo", "Larissa", "Thiago"]
SOBRENOMES = ["Silva", "Santos", "Oliveira", "Souza", "Rodrigues", "Ferreira", "Alves",
              "Pereira", "Lima", "Gomes", "Costa", "Ribeiro", "Martins", "Carvalho", "Rocha"]
CIDADES = [("São Paulo", "SP", 30), ("Campinas", "SP", 6), ("Santos", "SP", 3),
           ("Rio de Janeiro", "RJ", 14), ("Niterói", "RJ", 2), ("Belo Horizonte", "MG", 8),
           ("Curitiba", "PR", 6), ("Porto Alegre", "RS", 5), ("Florianópolis", "SC", 3),
           ("Salvador", "BA", 5), ("Recife", "PE", 4), ("Fortaleza", "CE", 4),
           ("Brasília", "DF", 6), ("Goiânia", "GO", 3), ("Manaus", "AM", 2), ("Belém", "PA", 2)]
SEGMENTOS = ["bronze", "prata", "ouro"]

CATEGORIAS = {
    "Eletrônicos": (["Smartphone", "Fone Bluetooth", "Smartwatch", "Notebook", "Tablet", "Caixa de Som"],
                    ["Samsung", "Apple", "Xiaomi", "JBL", "Lenovo", "Motorola"], (150, 9000)),
    "Casa": (["Cafeteira", "Air Fryer", "Liquidificador", "Aspirador", "Jogo de Panelas", "Luminária"],
             ["Mondial", "Philco", "Electrolux", "Tramontina", "Arno"], (60, 1500)),
    "Moda": (["Tênis", "Camiseta", "Jaqueta", "Calça Jeans", "Mochila", "Boné"],
             ["Nike", "Adidas", "Hering", "Levi's", "Puma"], (40, 900)),
    "Esportes": (["Bicicleta", "Halteres", "Tapete de Yoga", "Bola de Futebol", "Garrafa Térmica"],
                 ["Caloi", "Penalty", "Nike", "Decathlon", "Stanley"], (30, 3500)),
    "Livros": (["Livro de Python", "Livro de SQL", "Romance", "Biografia", "HQ", "Livro de Dados"],
               ["O'Reilly", "Novatec", "Companhia das Letras", "Intrínseca"], (25, 250)),
    "Beleza": (["Perfume", "Hidratante", "Secador", "Kit Maquiagem", "Protetor Solar"],
               ["Natura", "O Boticário", "L'Oréal", "Nivea", "Taiff"], (20, 600)),
}

CANAIS = [("organico", 40), ("pago", 30), ("email", 15), ("social", 15)]
DISPOSITIVOS = [("mobile", 60), ("desktop", 35), ("tablet", 5)]
# Probabilidade de compra varia por dispositivo (assim o funil tem algo interessante para mostrar)
FATOR_CONVERSAO = {"mobile": 0.8, "desktop": 1.3, "tablet": 1.0}
USER_AGENTS = {
    "mobile": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124 Mobile",
    "desktop": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124",
    "tablet": "Mozilla/5.0 (iPad; CPU OS 17_4 like Mac OS X) AppleWebKit/605.1.15 Safari/604.1",
}
BOT_UA = ["Googlebot/2.1 (+http://www.google.com/bot.html)", "Mozilla/5.0 (compatible; bingbot/2.0)",
          "AhrefsBot/7.0", "python-requests/2.31 crawler-bot"]
# Volume de sessões por hora do dia (pico à noite)
PESO_HORA = [2, 1, 1, 1, 1, 2, 3, 5, 6, 7, 8, 8, 9, 8, 8, 8, 8, 9, 10, 12, 14, 14, 10, 5]


def _escolhe(pares, rnd):
    itens, pesos = zip(*pares)
    return rnd.choices(itens, weights=pesos, k=1)[0]


# --------------------------------------------------------------------------
# Cadastros
# --------------------------------------------------------------------------
def gerar_clientes(n=5000, seed=SEED):
    """Retorna uma lista de dicts no formato do sistema de origem (com sujeira)."""
    rnd = random.Random(seed)
    cidades = [(c, uf) for c, uf, _ in CIDADES]
    pesos = [p for _, _, p in CIDADES]
    base = datetime(2026, 11, 1, tzinfo=timezone.utc)
    linhas = []
    for i in range(1, n + 1):
        nome = f"{rnd.choice(NOMES)} {rnd.choice(SOBRENOMES)}"
        cidade, uf = rnd.choices(cidades, weights=pesos, k=1)[0]
        dt_cad = datetime(2019, 1, 1) + timedelta(days=rnd.randint(0, 2400))
        email = f"{nome.lower().replace(' ', '.')}{i}@email.com"
        # sujeira: e-mails em maiúsculas ou vazios
        r = rnd.random()
        if r < 0.05:
            email = email.upper()
        elif r < 0.07:
            email = None
        # sujeira: UF com espaços / minúsculas
        if rnd.random() < 0.06:
            uf = rnd.choice([uf.lower(), f" {uf}", f"{uf} "])
        # sujeira: datas em dois formatos diferentes
        dt_txt = dt_cad.strftime("%d/%m/%Y") if rnd.random() < 0.25 else dt_cad.strftime("%Y-%m-%d")
        reg = {
            "id_cliente": i,
            "nome": nome,
            "email": email,
            "cidade": cidade,
            "uf": uf,
            "dt_cadastro": dt_txt,
            "segmento": rnd.choices(SEGMENTOS, weights=[60, 30, 10])[0],
            "atualizado_em": (base - timedelta(days=rnd.randint(30, 600))).strftime("%Y-%m-%d %H:%M:%S"),
        }
        linhas.append(reg)
        # sujeira: ~4% dos clientes têm uma 2a versão (mudaram de segmento/cidade)
        if rnd.random() < 0.04:
            nova = dict(reg)
            nova["segmento"] = rnd.choice(SEGMENTOS)
            nova["cidade"], nova["uf"] = rnd.choices(cidades, weights=pesos, k=1)[0]
            nova["atualizado_em"] = (base - timedelta(days=rnd.randint(0, 29))).strftime("%Y-%m-%d %H:%M:%S")
            linhas.append(nova)
    rnd.shuffle(linhas)
    return linhas


def gerar_produtos(n=500, seed=SEED):
    """Retorna (lista_bronze_com_sujeira, catalogo_limpo{id: (categoria, preco)})."""
    rnd = random.Random(seed + 1)
    base = datetime(2026, 11, 1)
    linhas, catalogo = [], {}
    cats = list(CATEGORIAS)
    for i in range(1, n + 1):
        cat = rnd.choice(cats)
        tipos, marcas, (pmin, pmax) = CATEGORIAS[cat]
        marca = rnd.choice(marcas)
        preco = round(rnd.uniform(pmin, pmax), 2)
        catalogo[i] = (cat, preco)
        # sujeira: preço às vezes vem no formato brasileiro "1.299,90"
        if rnd.random() < 0.2:
            preco_txt = f"{preco:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        else:
            preco_txt = f"{preco:.2f}"
        # sujeira: flag ativo em formatos variados
        ativo = rnd.choice(["S", "N", "true", "1", "sim"]) if rnd.random() < 0.15 else "S"
        reg = {
            "id_produto": i,
            "nome": f"{rnd.choice(tipos)} {marca} {rnd.randint(100, 999)}",
            # sujeira: categoria com caixa/espacos diferentes
            "categoria": rnd.choice([cat, cat.upper(), f" {cat}"]) if rnd.random() < 0.08 else cat,
            "marca": marca,
            "preco": preco_txt,
            "ativo": ativo,
            "atualizado_em": (base - timedelta(days=rnd.randint(20, 300))).strftime("%Y-%m-%d %H:%M:%S"),
        }
        linhas.append(reg)
        # sujeira: ~5% dos produtos tiveram reajuste de preço (2 versões)
        if rnd.random() < 0.05:
            nova = dict(reg)
            novo_preco = round(preco * rnd.uniform(0.85, 1.15), 2)
            catalogo[i] = (cat, novo_preco)
            nova["preco"] = f"{novo_preco:.2f}"
            nova["atualizado_em"] = (base - timedelta(days=rnd.randint(0, 19))).strftime("%Y-%m-%d %H:%M:%S")
            linhas.append(nova)
    rnd.shuffle(linhas)
    return linhas, catalogo


# --------------------------------------------------------------------------
# Eventos de clickstream
# --------------------------------------------------------------------------
def _ms(dt):
    return int(dt.timestamp() * 1000)


def gerar_sessao(inicio, catalogo, n_clientes, rnd, produtos_extras=None):
    """Gera os eventos de UMA sessão de navegação, a partir do instante `inicio` (datetime UTC).

    produtos_extras: ids de produtos que ainda NÃO existem no cadastro (lançamentos) - usado no streaming.
    """
    eventos = []
    session_id = uuid.UUID(int=rnd.getrandbits(128)).hex[:16]
    dispositivo = _escolhe(DISPOSITIVOS, rnd)
    canal = _escolhe(CANAIS, rnd)
    eh_bot = rnd.random() < 0.02
    ua = rnd.choice(BOT_UA) if eh_bot else USER_AGENTS[dispositivo]
    cliente = None if (eh_bot or rnd.random() < 0.3) else rnd.randint(1, n_clientes)
    ids = list(catalogo)
    if produtos_extras:
        ids = ids + list(produtos_extras) * 3  # lançamentos estão "em alta"
    t = inicio

    def evento(tipo, produto=None, qtd=None, preco=None, pedido=None):
        nonlocal t
        tipo_txt = tipo
        # sujeira: alguns front-ends mandam o tipo em maiúsculas
        if rnd.random() < 0.03:
            tipo_txt = tipo.upper()
        eventos.append({
            "event_id": str(uuid.UUID(int=rnd.getrandbits(128))),
            "ts": _ms(t),
            "session_id": session_id,
            "id_cliente": cliente,
            "id_produto": produto,
            "event_type": tipo_txt,
            "device": dispositivo,
            "utm_source": canal,
            "qtd": qtd,
            "preco": preco,
            "pedido_id": pedido,
            "user_agent": ua,
        })
        t = t + timedelta(seconds=rnd.randint(5, 120))

    if eh_bot:
        for _ in range(rnd.randint(15, 40)):
            evento("page_view", rnd.choice(ids))
        return eventos

    vistos = []
    for _ in range(rnd.randint(1, 8)):
        p = None if rnd.random() < 0.15 else rnd.choice(ids)  # None = home / busca
        evento("page_view", p)
        if p is not None:
            vistos.append(p)
    if not vistos:
        return eventos

    fator = FATOR_CONVERSAO[dispositivo]
    carrinho = []
    if rnd.random() < 0.35 * fator:
        for p in rnd.sample(vistos, k=min(len(vistos), rnd.randint(1, 3))):
            carrinho.append((p, rnd.choices([1, 2, 3], weights=[80, 15, 5])[0]))
            evento("add_to_cart", p)
        if len(carrinho) > 1 and rnd.random() < 0.15:
            p, _ = carrinho.pop()
            evento("remove_from_cart", p)
    if carrinho and rnd.random() < 0.55 * fator:
        evento("checkout")
        if rnd.random() < 0.7:
            pedido = "PED-" + uuid.UUID(int=rnd.getrandbits(128)).hex[:10].upper()
            for p, q in carrinho:
                preco = catalogo[p][1] if p in catalogo else round(rnd.uniform(200, 4000), 2)
                evento("purchase", p, q, preco, pedido)
    return eventos


def gerar_eventos_dia(dia, catalogo, n_clientes, sessoes=5000, seed=SEED):
    """Gera todos os eventos de um dia (date). Retorna lista de dicts (com duplicatas propositais)."""
    rnd = random.Random(f"{seed}-{dia.isoformat()}")
    eventos = []
    for _ in range(sessoes):
        hora = rnd.choices(range(24), weights=PESO_HORA)[0]
        # horário local de São Paulo (UTC-3) convertido para UTC
        inicio = datetime(dia.year, dia.month, dia.day, hora, rnd.randint(0, 59), rnd.randint(0, 59),
                          tzinfo=timezone.utc) + timedelta(hours=3)
        eventos.extend(gerar_sessao(inicio, catalogo, n_clientes, rnd))
    # sujeira: ~1% dos eventos reenviados pelo app (mesmo event_id)
    dups = [dict(e) for e in rnd.sample(eventos, k=len(eventos) // 100)]
    eventos.extend(dups)
    return eventos


def para_jsonl(registros):
    return "\n".join(json.dumps(r, ensure_ascii=False) for r in registros) + "\n"

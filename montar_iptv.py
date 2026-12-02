#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Monta uma lista IPTV (.m3u) enxuta para o DeepPlay / PS3.

- Baixa as listas publicas do iptv-org (canais gratuitos)
- Separa por categoria: Ao Vivo, Filmes, Series, Novelas, Infantil, Esportes...
- Testa cada link e joga fora os que nao funcionam
- Coloca canais em portugues na frente
- Gera o arquivo lista_ps3.m3u

Uso no Termux:
    pkg install python
    python montar_iptv.py
    python montar_iptv.py LINK_OU_ARQUIVO_DA_LISTA   # junta uma lista sua (pode passar varias)
"""

import os
import re
import shutil
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

# ---------------- CONFIGURACAO (pode mexer) ----------------

# Quantos canais no maximo em cada categoria (ordem = ordem na lista final)
LIMITES = {
    "Ao Vivo": 150,
    "Filmes": 120,
    "Séries": 90,
    "Novelas": 25,
    "Infantil": 90,
    "Esportes": 80,
    "Notícias": 60,
    "Documentários": 60,
    "Música": 60,
    "Comédia": 35,
    "Culinária": 30,
    "Educação": 35,
    "Estilo de Vida": 45,
    "Clássicos": 30,
    "Religião": 35,
}

MAX_ALTURA = 720      # ignora canais marcados acima disso (PS3 e fraco). 0 = nao filtrar
TIMEOUT = 8           # segundos para testar cada link
THREADS = 32          # testes ao mesmo tempo (diminua se a internet engasgar)
MANTER_LOGOS = True   # guarda a imagem do canal (aparece antes do nome no plugin)
SAIDA = "lista_ps3.m3u"

# ------------------------------------------------------------

BASE = "https://iptv-org.github.io/iptv/"

# Fontes em portugues (ganham prioridade)
FONTES_PT = [
    BASE + "countries/br.m3u",
    BASE + "languages/por.m3u",
    BASE + "countries/pt.m3u",
]

# Fontes por categoria (qualquer idioma, entram depois dos em portugues)
# Free-TV: canais abertos, com os links oficiais das proprias emissoras
FREE_TV = "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8"

FONTES_EXTRA = [
    BASE + "categories/%s.m3u" % c
    for c in (
        "movies", "series", "kids", "animation", "family", "sports", "news",
        "business", "documentary", "entertainment", "general", "music",
        "comedy", "cooking", "education", "science", "culture", "lifestyle",
        "travel", "outdoor", "auto", "relax", "classic", "religious", "public",
    )
]

UA = "VLC/3.0.18 LibVLC/3.0.18"


def baixar(url):
    print("  baixando", url.replace(BASE, ""))
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.read().decode("utf-8", errors="replace")
    except Exception as e:
        print("    falhou:", e)
        return ""


def parse(texto):
    itens = []
    info = None
    for linha in texto.splitlines():
        linha = linha.strip()
        if linha.startswith("#EXTINF"):
            info = linha
        elif linha.startswith("http") and info:
            nome = info.rsplit(",", 1)[-1].strip()
            g = re.search(r'group-title="([^"]*)"', info)
            lg = re.search(r'tvg-logo="([^"]*)"', info)
            itens.append({
                "nome": nome,
                "url": linha,
                "grupo": (g.group(1) if g else "").lower(),
                "logo": lg.group(1) if lg else "",
                "pt": False,
            })
            info = None
    return itens


def altura(nome):
    m = re.search(r"\((\d{3,4})p\)", nome)
    return int(m.group(1)) if m else None


def limpar_nome(nome):
    nome = re.sub(r"\[[^\]]*\]", "", nome)  # tira [Geo-blocked], [Not 24/7]...
    return re.sub(r"\s+", " ", nome).strip()


def chave_nome(nome):
    n = re.sub(r"\([^)]*\)|\[[^\]]*\]", "", nome.lower())
    return re.sub(r"\W+", "", n)


def _tem(texto, palavras):
    return any(p in texto for p in palavras)


def classificar(item):
    n = item["nome"].lower()
    g = item["grupo"]
    if "novela" in n or "novela" in g:
        return "Novelas"
    if _tem(g, ("kids", "animation", "family", "infantil", "desenho", "crian")) or "infantil" in n:
        return "Infantil"
    if _tem(g, ("movies", "filme", "cinema")):
        return "Filmes"
    if _tem(g, ("series", "séri", "seri")):
        return "Séries"
    if _tem(g, ("sport", "esporte", "futebol")):
        return "Esportes"
    if _tem(g, ("news", "business", "notícia", "noticia", "jornal")):
        return "Notícias"
    if "document" in g:
        return "Documentários"
    if _tem(g, ("music", "música", "musica")):
        return "Música"
    if _tem(g, ("comed", "humor")):
        return "Comédia"
    if _tem(g, ("cooking", "culin", "receita")):
        return "Culinária"
    if _tem(g, ("educa", "science", "ciência", "ciencia", "culture", "cultura")):
        return "Educação"
    if _tem(g, ("lifestyle", "estilo", "travel", "viagem", "outdoor", "auto", "relax")):
        return "Estilo de Vida"
    if _tem(g, ("classic", "clássic", "classic")):
        return "Clássicos"
    if _tem(g, ("relig", "gospel", "igreja")):
        return "Religião"
    return "Ao Vivo"


def testar(item):
    url = item["url"]
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            if r.getcode() != 200:
                return False
            tipo = (r.headers.get("Content-Type") or "").lower()
            dados = r.read(4096)
    except Exception:
        return False
    if not dados or "text/html" in tipo:
        return False
    if ".m3u8" in url.lower() or "mpegurl" in tipo:
        return b"#EXTM3U" in dados
    return True


def main():
    print("1/4 Baixando listas do iptv-org...")
    todos = {}
    pt_urls = set()

    # Listas extras passadas na linha de comando (link ou arquivo): ganham prioridade
    for a in sys.argv[1:]:
        if os.path.isfile(a):
            print("  lendo arquivo", a)
            with open(a, encoding="utf-8", errors="replace") as f:
                texto = f.read()
        else:
            texto = baixar(a)
        achados = parse(texto)
        print("    %d canais nessa lista" % len(achados))
        for it in achados:
            pt_urls.add(it["url"])
            todos.setdefault(it["url"], it)

    for u in FONTES_PT:
        for it in parse(baixar(u)):
            pt_urls.add(it["url"])
            todos.setdefault(it["url"], it)
    # Free-TV: os canais do Brasil ganham prioridade; o resto entra normal
    for it in parse(baixar(FREE_TV)):
        g = it["grupo"]
        if "brazil" in g or "brasil" in g:
            pt_urls.add(it["url"])
        todos.setdefault(it["url"], it)

    for u in FONTES_EXTRA:
        for it in parse(baixar(u)):
            todos.setdefault(it["url"], it)

    if not todos:
        print("\nNao consegui baixar nada. Confira a internet e tente de novo.")
        sys.exit(1)

    for url, it in todos.items():
        it["pt"] = url in pt_urls

    print("\n2/4 Separando por categoria (%d canais encontrados)..." % len(todos))
    por_cat = {c: [] for c in LIMITES}
    for it in todos.values():
        h = altura(it["nome"])
        if MAX_ALTURA and h and h > MAX_ALTURA:
            continue
        por_cat[classificar(it)].append(it)
    for lista in por_cat.values():
        lista.sort(key=lambda i: (not i["pt"], i["nome"].lower()))

    print("\n3/4 Testando os links (pode demorar alguns minutos)...")
    resultado = []
    total = 0
    for cat, limite in LIMITES.items():
        cand = por_cat[cat][: limite * 3]
        if not cand:
            print("  %-14s 0 (nada encontrado)" % cat)
            resultado.append((cat, []))
            continue
        with ThreadPoolExecutor(THREADS) as ex:
            funcionou = list(ex.map(testar, cand))
        vistos = set()
        bons = []
        for it, ok in zip(cand, funcionou):
            if not ok:
                continue
            k = chave_nome(it["nome"])
            if k in vistos:
                continue
            vistos.add(k)
            bons.append(it)
            if len(bons) >= limite:
                break
        total += len(bons)
        print("  %-14s %d funcionando (testados %d)" % (cat, len(bons), len(cand)))
        resultado.append((cat, bons))

    print("\n4/4 Gravando %s ..." % SAIDA)
    with open(SAIDA, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for cat, bons in resultado:
            for it in bons:
                logo = ' tvg-logo="%s"' % it["logo"] if (MANTER_LOGOS and it["logo"]) else ""
                f.write('#EXTINF:-1%s group-title="%s",%s\n%s\n'
                        % (logo, cat, limpar_nome(it["nome"]), it["url"]))

    print("\nPronto! %d canais em %s" % (total, os.path.abspath(SAIDA)))

    # Copia para a pasta Downloads do celular, se o Termux tiver acesso
    destino = os.path.expanduser("~/storage/downloads")
    if os.path.isdir(destino):
        if os.path.realpath(destino) == os.path.realpath(os.path.dirname(os.path.abspath(SAIDA))):
            print("O arquivo ja esta na pasta Downloads.")
        else:
            shutil.copy(SAIDA, destino)
            print("Copia salva tambem em", destino)
    else:
        print("Dica: rode 'termux-setup-storage' para eu poder copiar o arquivo para o Downloads.")


if __name__ == "__main__":
    main()

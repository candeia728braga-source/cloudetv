#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gera o plugin "Cloude TV" para o Movian (PS3) com a lista JA EMBUTIDA.

Uso no Termux:
    python gerar_plugin.py                       # usa lista_ps3.m3u da pasta atual
    python gerar_plugin.py minha_lista.m3u       # usa outra lista
    python gerar_plugin.py lista_ps3.m3u URL     # URL = link "raw" da lista no GitHub
                                                 # (o plugin tenta baixar lista nova
                                                 #  ao abrir; sem internet usa a embutida)

Saida: cloudetv.zip (copiado tambem para ~/storage/downloads se existir).
"""

import json
import os
import re
import shutil
import sys
import zipfile

ID = "cloudetv"
TITULO = "Cloude TV"
VERSAO = "1.1.0"


def ler_lista(caminho):
    """Le o M3U e devolve [[categoria, nome, url, logo], ...] na ordem do arquivo."""
    canais = []
    info = None
    with open(caminho, encoding="utf-8", errors="replace") as f:
        for linha in f:
            linha = linha.strip()
            if linha.startswith("#EXTINF"):
                info = linha
            elif linha.startswith("http") and info:
                nome = info.rsplit(",", 1)[-1].strip()
                g = re.search(r'group-title="([^"]*)"', info)
                cat = g.group(1).strip() if g and g.group(1).strip() else "Ao Vivo"
                lg = re.search(r'tvg-logo="([^"]*)"', info)
                canais.append([cat, nome, linha, lg.group(1) if lg else ""])
                info = None
    return canais


JS = r'''/*
 * Cloude TV - plugin para o Movian (PS3)
 * Lista embutida + atualizacao opcional pela internet.
 */
(function(plugin) {
  var PREFIX = "__ID__";
  var LISTA_ONLINE = __ONLINE__;   // link da lista na internet ("" = desligado)

  // [categoria, nome, url, logo]
  var CANAIS = __CANAIS__;

  function getHttp() {
    try { return require("movian/http"); } catch (e) {}
    try { return require("showtime/http"); } catch (e2) {}
    return null;
  }

  function lerM3U(texto) {
    var linhas = String(texto).split(/\r?\n/);
    var lista = [];
    var info = null;
    for (var i = 0; i < linhas.length; i++) {
      var l = linhas[i].replace(/^\s+|\s+$/g, "");
      if (l.indexOf("#EXTINF") === 0) {
        info = l;
      } else if (l.indexOf("http") === 0 && info) {
        var nome = info.substring(info.lastIndexOf(",") + 1).replace(/^\s+|\s+$/g, "");
        var g = /group-title="([^"]*)"/.exec(info);
        var cat = (g && g[1]) ? g[1] : "Ao Vivo";
        var lg = /tvg-logo="([^"]*)"/.exec(info);
        lista.push([cat, nome, l, lg ? lg[1] : ""]);
        info = null;
      }
    }
    return lista;
  }

  // Tenta baixar lista nova; se falhar, usa a embutida.
  function getCanais() {
    if (LISTA_ONLINE) {
      try {
        var http = getHttp();
        if (http) {
          var resp = http.request(LISTA_ONLINE, {});
          var nova = lerM3U(resp.toString());
          if (nova.length > 0) return nova;
        }
      } catch (e) {}
    }
    return CANAIS;
  }

  function urlParaTocar(u) {
    return /\.m3u8(\?|$)/i.test(u) ? "hls:" + u : u;
  }

  function categorias(canais) {
    var ordem = [];
    var cont = {};
    for (var i = 0; i < canais.length; i++) {
      var c = canais[i][0];
      if (!cont[c]) { cont[c] = 0; ordem.push(c); }
      cont[c]++;
    }
    return { ordem: ordem, cont: cont };
  }

  plugin.createService("__TITULO__", PREFIX + ":start", "tv", true);

  plugin.addURI(PREFIX + ":start", function(page) {
    page.type = "directory";
    page.contents = "items";
    page.metadata.title = "__TITULO__";
    var canais = getCanais();
    var cats = categorias(canais);
    for (var i = 0; i < cats.ordem.length; i++) {
      var c = cats.ordem[i];
      page.appendItem(PREFIX + ":cat:" + encodeURIComponent(c), "directory", {
        title: c + " (" + cats.cont[c] + ")"
      });
    }
    page.loading = false;
  });

  plugin.addURI(PREFIX + ":cat:(.*)", function(page, cat) {
    cat = decodeURIComponent(cat);
    page.type = "directory";
    page.contents = "items";
    page.metadata.title = cat;
    var canais = getCanais();
    for (var i = 0; i < canais.length; i++) {
      if (canais[i][0] !== cat) continue;
      var meta = { title: canais[i][1] };
      if (canais[i][3]) meta.icon = canais[i][3];   // imagem do canal antes do nome
      page.appendItem(urlParaTocar(canais[i][2]), "video", meta);
    }
    page.loading = false;
  });
})(this);
'''


def main():
    args = [a for a in sys.argv[1:]]
    lista = args[0] if args else "lista_ps3.m3u"
    online = args[1] if len(args) > 1 else ""

    if not os.path.isfile(lista):
        print("Nao achei o arquivo:", lista)
        print("Rode o montar_iptv.py antes, ou passe o caminho da lista.")
        sys.exit(1)

    canais = ler_lista(lista)
    if not canais:
        print("A lista esta vazia ou fora do formato M3U.")
        sys.exit(1)

    js = (JS.replace("__ID__", ID)
            .replace("__TITULO__", TITULO)
            .replace("__ONLINE__", json.dumps(online))
            .replace("__CANAIS__", json.dumps(canais, ensure_ascii=True, separators=(",", ":"))))

    manifesto = {
        "type": "ecmascript",
        "apiversion": 1,
        "id": ID,
        "file": ID + ".js",
        "title": TITULO,
        "version": VERSAO,
        "author": "Cloude TV",
        "category": "tv",
        "synopsis": "TV ao vivo, filmes, series, infantil e esportes",
        "description": "Lista de canais ja embutida, com imagem e organizada por categoria.",
    }

    saida = ID + ".zip"
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("plugin.json", json.dumps(manifesto, ensure_ascii=False, indent=2))
        z.writestr(ID + ".js", js)

    cats = {}
    for c in canais:
        cats[c[0]] = cats.get(c[0], 0) + 1
    print("Plugin gerado: %s (%d canais)" % (os.path.abspath(saida), len(canais)))
    for c, n in cats.items():
        print("  %-14s %d" % (c, n))
    if online:
        print("Atualizacao online ligada:", online)

    destino = os.path.expanduser("~/storage/downloads")
    if os.path.isdir(destino):
        if os.path.realpath(destino) == os.path.realpath(os.path.dirname(os.path.abspath(saida))):
            print("O arquivo ja esta na pasta Downloads.")
        else:
            shutil.copy(saida, destino)
            print("Copia salva tambem em", destino)
    else:
        print("Dica: rode 'termux-setup-storage' para copiar o zip pro Downloads.")


if __name__ == "__main__":
    main()

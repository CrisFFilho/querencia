"""O sistema como app no celular: manifest, service worker e a página de "sem conexão".

Ficam na raiz do site (/manifest.webmanifest e /sw.js) porque o service worker só cuida das
páginas que estão abaixo do endereço dele.
"""

from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.views.decorators.cache import never_cache

COR_TEMA = "#10b981"
COR_FUNDO = "#fffbeb"


def manifest(request):
    dados = {
        "name": "Querência · CTG",
        "short_name": "Querência",
        "description": "Pessoas, ensaios, mensalidades e caixas do CTG.",
        "lang": "pt-BR",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait",
        "theme_color": COR_TEMA,
        "background_color": COR_FUNDO,
        "icons": [
            {"src": static("app/icone-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("app/icone-512.png"), "sizes": "512x512", "type": "image/png"},
            {
                "src": static("app/icone-maskable-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
        "shortcuts": [
            {"name": "Fazer chamada", "short_name": "Chamada", "url": "/ensaios/"},
            {"name": "Mensalidades", "url": "/mensalidades/"},
            {"name": "Quem está devendo", "short_name": "Devendo", "url": "/cobrancas/devedores/"},
        ],
    }
    resposta = JsonResponse(dados, json_dumps_params={"ensure_ascii": False})
    resposta["Content-Type"] = "application/manifest+json; charset=utf-8"
    return resposta


# Sem cache de páginas: o sistema mostra dinheiro e presença, então sempre vai à rede.
# Só guarda a página de "sem conexão" para mostrar quando o Wi-Fi cair.
SERVICE_WORKER = """
const VERSAO = "querencia-v1";
const OFFLINE = "/offline/";

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSAO).then((c) => c.add(OFFLINE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((nomes) => Promise.all(nomes.filter((n) => n !== VERSAO).map((n) => caches.delete(n))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  if (e.request.mode !== "navigate") return;
  e.respondWith(fetch(e.request).catch(() => caches.match(OFFLINE)));
});
"""


@never_cache
def service_worker(request):
    resposta = HttpResponse(SERVICE_WORKER.strip() + "\n", content_type="text/javascript")
    resposta["Service-Worker-Allowed"] = "/"
    return resposta


def offline(request):
    return render(request, "core/offline.html")

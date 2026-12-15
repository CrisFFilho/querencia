from django.urls import path

from . import agenda, views, views_app

app_name = "core"

urlpatterns = [
    path("", views.painel, name="painel"),
    path("manifest.webmanifest", views_app.manifest, name="manifest"),
    path("sw.js", views_app.service_worker, name="service_worker"),
    path("offline/", views_app.offline, name="offline"),
    path("agenda.ics", agenda.agenda_ics, name="agenda"),
    path("invernada/", views.escolher_invernada, name="invernada"),
    path("configuracoes/", views.configuracoes, name="configuracoes"),
    path("configuracoes/mensalidade/", views.config_salvar, name="config_salvar"),
    path("configuracoes/valor/<int:invernada_pk>/", views.valor_salvar, name="valor_salvar"),
    path("configuracoes/funcoes/nova/", views.FuncaoCriar.as_view(), name="funcao_criar"),
    path("configuracoes/funcoes/<int:pk>/", views.FuncaoEditar.as_view(), name="funcao_editar"),
    path(
        "configuracoes/funcoes/<int:pk>/excluir/",
        views.FuncaoExcluir.as_view(),
        name="funcao_excluir",
    ),
    path("configuracoes/invernadas/nova/", views.InvernadaCriar.as_view(), name="invernada_criar"),
    path(
        "configuracoes/invernadas/<int:pk>/",
        views.InvernadaEditar.as_view(),
        name="invernada_editar",
    ),
    path(
        "configuracoes/invernadas/<int:pk>/excluir/",
        views.InvernadaExcluir.as_view(),
        name="invernada_excluir",
    ),
]

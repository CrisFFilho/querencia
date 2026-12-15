from django.urls import path

from . import exportar, prestacao, views

app_name = "caixas"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("novo/", views.CaixaCriar.as_view(), name="criar"),
    path("transferir/", views.TransferenciaView.as_view(), name="transferir"),
    path("prestacao-de-contas/", prestacao.prestacao, name="prestacao"),
    path("<int:pk>/", views.detalhe, name="detalhe"),
    path("<int:pk>/editar/", views.CaixaEditar.as_view(), name="editar"),
    path("<int:pk>/excel/", exportar.excel, name="excel"),
    path("<int:pk>/imprimir/", exportar.imprimir, name="imprimir"),
    path("<int:pk>/excluir/", views.CaixaExcluir.as_view(), name="excluir"),
    path("lancamentos/novo/", views.LancamentoCriar.as_view(), name="lancamento_criar"),
    path(
        "lancamentos/<int:pk>/editar/", views.LancamentoEditar.as_view(), name="lancamento_editar"
    ),
    path(
        "lancamentos/<int:pk>/excluir/",
        views.LancamentoExcluir.as_view(),
        name="lancamento_excluir",
    ),
]

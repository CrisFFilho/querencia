from django.urls import path

from . import exportar, views

app_name = "mensalidades"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("<int:ano>/<int:mes>/", views.lista, name="mes"),
    path("gerar/", views.gerar, name="gerar"),
    path("ano/<int:ano>/", views.resumo_ano, name="ano"),
    path("<int:ano>/<int:mes>/gerar/", views.gerar_mes, name="gerar_mes"),
    path("<int:ano>/<int:mes>/csv/", exportar.csv_mes, name="csv"),
    path("<int:ano>/<int:mes>/excel/", exportar.excel_mes, name="excel"),
    path("<int:pk>/incluir/", views.incluir, name="incluir"),
    path("<int:pk>/incluir-todos/", views.incluir_todos, name="incluir_todos"),
    path("<int:pk>/editar/", views.MensalidadeEditar.as_view(), name="editar"),
    path("<int:pk>/excluir/", views.MensalidadeExcluir.as_view(), name="excluir"),
    path("linha/<int:pk>/", views.linha, name="linha"),
    path("linha/<int:pk>/pagar/", views.pagar, name="pagar"),
    path("linha/<int:pk>/desfazer/", views.desfazer, name="desfazer"),
    path("linha/<int:pk>/editar/", views.LinhaEditar.as_view(), name="linha_editar"),
    path("linha/<int:pk>/excluir/", views.LinhaExcluir.as_view(), name="linha_excluir"),
]

from django.urls import path

from . import views

app_name = "cobrancas"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("nova/", views.CobrancaCriar.as_view(), name="criar"),
    path("devedores/", views.devedores, name="devedores"),
    path(
        "devedores/<str:tipo>/<int:pk>/pagar/",
        views.devedores_pagar,
        name="devedores_pagar",
    ),
    path("<int:pk>/", views.detalhe, name="detalhe"),
    path("<int:pk>/editar/", views.CobrancaEditar.as_view(), name="editar"),
    path("<int:pk>/excluir/", views.CobrancaExcluir.as_view(), name="excluir"),
    path("<int:cobranca_pk>/parcelas/nova/", views.ParcelaCriar.as_view(), name="parcela_criar"),
    path("parcela/<int:pk>/", views.parcela, name="parcela"),
    path("parcela/<int:pk>/pagar/", views.parcela_pagar, name="parcela_pagar"),
    path("parcela/<int:pk>/desfazer/", views.parcela_desfazer, name="parcela_desfazer"),
    path("parcela/<int:pk>/editar/", views.ParcelaEditar.as_view(), name="parcela_editar"),
    path("parcela/<int:pk>/excluir/", views.ParcelaExcluir.as_view(), name="parcela_excluir"),
]

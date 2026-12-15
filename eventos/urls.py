from django.urls import path

from . import ficha, views

app_name = "eventos"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("novo/", views.EventoCriar.as_view(), name="criar"),
    path("<int:pk>/", views.detalhe, name="detalhe"),
    path("<int:pk>/editar/", views.EventoEditar.as_view(), name="editar"),
    path("<int:pk>/excluir/", views.EventoExcluir.as_view(), name="excluir"),
    path("<int:pk>/inscricao/", ficha.excel, name="inscricao"),
    path("<int:pk>/participantes/", views.participante_adicionar, name="participante_adicionar"),
    path(
        "<int:pk>/participantes/invernada/",
        views.participante_invernada,
        name="participante_invernada",
    ),
    path(
        "<int:pk>/participantes/<int:participante_pk>/remover/",
        views.participante_remover,
        name="participante_remover",
    ),
]

from django.urls import path

from . import views

app_name = "cadastro"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("nova/", views.PessoaCriar.as_view(), name="criar"),
    path("conferir/", views.conferir, name="conferir"),
    path("<int:pk>/", views.detalhe, name="detalhe"),
    path("<int:pk>/editar/", views.PessoaEditar.as_view(), name="editar"),
    path("<int:pk>/excluir/", views.PessoaExcluir.as_view(), name="excluir"),
    path("<int:pk>/responsaveis/", views.responsavel_adicionar, name="responsavel_adicionar"),
    path(
        "<int:pk>/responsaveis/<int:vinculo_pk>/remover/",
        views.responsavel_remover,
        name="responsavel_remover",
    ),
]

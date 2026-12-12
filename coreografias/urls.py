from django.urls import path

from . import views

app_name = "coreografias"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("nova/", views.MusicaCriar.as_view(), name="criar"),
    path("<int:pk>/", views.escalacao, name="escalacao"),
    path("<int:pk>/editar/", views.MusicaEditar.as_view(), name="editar"),
    path("<int:pk>/excluir/", views.MusicaExcluir.as_view(), name="excluir"),
    path("<int:pk>/momentos/novo/", views.momento_criar, name="momento_criar"),
    path("momento/<int:pk>/editar/", views.MomentoEditar.as_view(), name="momento_editar"),
    path("momento/<int:pk>/excluir/", views.MomentoExcluir.as_view(), name="momento_excluir"),
    path("momento/<int:pk>/posicionar/", views.posicionar, name="posicionar"),
    path("momento/<int:pk>/remover/", views.remover, name="remover"),
    path("momento/<int:pk>/limpar/", views.limpar, name="limpar"),
]

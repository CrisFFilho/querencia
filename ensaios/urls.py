from django.urls import path

from . import views

app_name = "ensaios"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("abrir/", views.abrir, name="abrir"),
    path("horarios/novo/", views.HorarioCriar.as_view(), name="horario_criar"),
    path("horarios/<int:pk>/", views.HorarioEditar.as_view(), name="horario_editar"),
    path("horarios/<int:pk>/excluir/", views.HorarioExcluir.as_view(), name="horario_excluir"),
    path("<int:pk>/", views.chamada, name="chamada"),
    path("<int:pk>/editar/", views.EnsaioEditar.as_view(), name="editar"),
    path("<int:pk>/excluir/", views.EnsaioExcluir.as_view(), name="excluir"),
    path("<int:pk>/realizado/", views.alternar_realizado, name="alternar_realizado"),
    path("<int:pk>/pessoa/<int:pessoa_pk>/", views.marcar, name="marcar"),
    path("<int:pk>/pessoa/<int:pessoa_pk>/motivo/", views.motivo, name="motivo"),
]

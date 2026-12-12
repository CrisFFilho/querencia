from django.urls import path

from . import views

app_name = "acervo"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("nova/", views.PilchaCriar.as_view(), name="criar"),
    path("<int:pk>/", views.detalhe, name="detalhe"),
    path("<int:pk>/editar/", views.PilchaEditar.as_view(), name="editar"),
    path("<int:pk>/excluir/", views.PilchaExcluir.as_view(), name="excluir"),
    path("<int:pk>/emprestar/", views.emprestar, name="emprestar"),
    path("emprestimo/<int:pk>/devolver/", views.devolver, name="devolver"),
    path("emprestimo/<int:pk>/editar/", views.EmprestimoEditar.as_view(), name="emprestimo_editar"),
]

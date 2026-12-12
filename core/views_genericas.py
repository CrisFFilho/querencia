"""Telas de formulário e exclusão reaproveitadas por todos os módulos."""

import json

from django.contrib import messages
from django.db.models import ProtectedError
from django.http import HttpResponseRedirect
from django.views.generic import CreateView, DeleteView, UpdateView


class FormularioMixin:
    template_name = "core/form.html"
    emoji = "📝"
    titulo = ""
    subtitulo = ""
    mensagem_sucesso = "Salvo! ✨"

    def get_titulo(self):
        return self.titulo

    def get_voltar_url(self):
        if self.request.GET.get("voltar"):
            return self.request.GET["voltar"]
        if getattr(self, "object", None) is None and self.success_url:
            return str(self.success_url)
        try:
            return self.get_success_url()
        except AttributeError:
            return ""

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            emoji=self.emoji,
            titulo=self.get_titulo(),
            subtitulo=self.subtitulo,
            voltar_url=self.get_voltar_url(),
        )
        return ctx

    def form_valid(self, form):
        resposta = super().form_valid(form)
        messages.success(self.request, self.mensagem_sucesso)
        return resposta


class CriarView(FormularioMixin, CreateView):
    pass


class EditarView(FormularioMixin, UpdateView):
    pass


class ExcluirView(DeleteView):
    template_name = "core/confirmar.html"
    emoji = "🗑️"
    mensagem_sucesso = "Excluído."

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(emoji=self.emoji, voltar_url=self.request.GET.get("voltar", ""))
        return ctx

    def form_valid(self, form):
        sucesso = self.get_success_url()
        try:
            self.object.delete()
        except ProtectedError:
            messages.error(
                self.request,
                "Não dá para excluir: existem registros ligados a este. "
                "Remova-os antes (ou marque como inativo, se for uma pessoa).",
            )
            return HttpResponseRedirect(self.request.GET.get("voltar") or sucesso)
        messages.success(self.request, self.mensagem_sucesso)
        return HttpResponseRedirect(sucesso)


def avisar(resposta, texto, tipo="sucesso", confete=False):
    """Dispara um aviso (e, se quiser, confete) numa resposta HTMX."""
    eventos = {"toast": {"texto": texto, "tipo": tipo}}
    if confete:
        eventos["confete"] = True
    resposta["HX-Trigger"] = json.dumps(eventos)
    return resposta

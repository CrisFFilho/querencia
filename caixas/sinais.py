"""Mantém o lançamento de um pagamento em dia quando o pagamento muda por qualquer caminho
(desfazer, editar valor ou data, área técnica)."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from cobrancas.models import Parcela
from mensalidades.models import MensalidadePessoa

from .services import sincronizar


@receiver(post_save, sender=MensalidadePessoa)
@receiver(post_save, sender=Parcela)
def acompanhar_pagamento(sender, instance, raw=False, **kwargs):
    if not raw:
        sincronizar(instance)

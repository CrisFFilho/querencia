from django.core.management.base import BaseCommand

from ensaios.services import SEMANAS_A_FRENTE, gerar_agendas


class Command(BaseCommand):
    help = (
        f"Cria os ensaios dos horários fixos até {SEMANAS_A_FRENTE} semanas à frente "
        "(pode rodar quantas vezes quiser)."
    )

    def handle(self, *args, **options):
        criados = gerar_agendas()
        if not criados:
            self.stdout.write("Agenda de ensaios em dia: nada para criar.")
            return
        for ensaio in criados:
            self.stdout.write(self.style.SUCCESS(f"Ensaio agendado: {ensaio}"))

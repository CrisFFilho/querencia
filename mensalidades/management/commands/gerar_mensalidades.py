from django.core.management.base import BaseCommand, CommandError

from mensalidades.services import ErroMensalidade, gerar_mensalidades


class Command(BaseCommand):
    help = "Gera as mensalidades que faltam até o mês atual (pode rodar quantas vezes quiser)."

    def handle(self, *args, **options):
        try:
            criadas = gerar_mensalidades()
        except ErroMensalidade as erro:
            raise CommandError(f"Não deu para gerar as mensalidades: {erro}") from erro
        if not criadas:
            self.stdout.write("Mensalidades em dia: nada para gerar.")
            return
        for m in criadas:
            self.stdout.write(
                self.style.SUCCESS(f"Mensalidade {m} gerada com {m.linhas.count()} dançarino(s).")
            )

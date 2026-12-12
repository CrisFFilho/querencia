from django.db import migrations


def criar(apps, schema_editor):
    Configuracao = apps.get_model("mensalidades", "ConfiguracaoMensalidade")
    Configuracao.objects.get_or_create(
        pk=1, defaults={"dia_limite": 10, "regra_multiplas_invernadas": "PRINCIPAL"}
    )


class Migration(migrations.Migration):
    dependencies = [("mensalidades", "0001_initial")]

    operations = [migrations.RunPython(criar, migrations.RunPython.noop)]

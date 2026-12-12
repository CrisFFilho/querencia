"""Cada música ganha o "Momento 1", e as posições que já existiam passam para ele."""

from django.db import migrations


def mover_para_momento(apps, schema_editor):
    Musica = apps.get_model("coreografias", "Musica")
    Momento = apps.get_model("coreografias", "Momento")
    Posicao = apps.get_model("coreografias", "Posicao")
    for musica in Musica.objects.all():
        momento = Momento.objects.create(musica=musica, descricao="Momento 1", ordem=1)
        Posicao.objects.filter(musica=musica).update(momento=momento)


class Migration(migrations.Migration):
    dependencies = [("coreografias", "0002_momentos")]

    operations = [migrations.RunPython(mover_para_momento, migrations.RunPython.noop)]

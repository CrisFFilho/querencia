from django.db import migrations

INVERNADAS = ["Dente de Leite", "Pré Mirim", "Mirim", "Juvenil", "Adulta", "Veterana", "Xiru"]

FUNCOES = [
    "Dançarino",
    "Patrão",
    "Vice Patrão",
    "Tesoureiro",
    "Coordenador Geral",
    *[f"Coordenador da {i}" for i in INVERNADAS],
    *[f"Instrutor da {i}" for i in INVERNADAS],
    "Capataz",
    "Sota-Capataz",
    "Secretário",
    "Conselheiro",
    "Diretor Cultural",
    "Diretor Campeiro",
    "Diretor Artístico",
    "Prenda",
    "Peão",
    "Gaiteiro/Músico",
    "Declamador",
    "Sócio",
]


def criar(apps, schema_editor):
    Invernada = apps.get_model("cadastro", "Invernada")
    Funcao = apps.get_model("cadastro", "Funcao")
    for nome in INVERNADAS:
        Invernada.objects.get_or_create(descricao=nome)
    for nome in FUNCOES:
        Funcao.objects.get_or_create(descricao=nome)


class Migration(migrations.Migration):
    dependencies = [("cadastro", "0001_initial")]

    operations = [migrations.RunPython(criar, migrations.RunPython.noop)]

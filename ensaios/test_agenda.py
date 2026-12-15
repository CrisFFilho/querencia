"""Agenda de ensaios: horários fixos, ensaios futuros, falta avisada antes e aviso do WhatsApp."""

from datetime import date, time, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from cadastro.models import Invernada, Pessoa
from ensaios.forms import EnsaioForm
from ensaios.models import DiaSemana, Ensaio, Falta, HorarioEnsaio
from ensaios.services import aviso_whatsapp, gerar_agenda, remover_horario, reprogramar

pytestmark = pytest.mark.django_db

SEGUNDA = date(2026, 12, 14)


@pytest.fixture
def juvenil():
    return Invernada.objects.get(descricao="Juvenil")


@pytest.fixture
def terca(juvenil):
    return HorarioEnsaio.objects.create(
        invernada=juvenil, dia_semana=DiaSemana.TERCA, horario=time(19, 30), local="Galpão"
    )


def _datas(horario):
    return sorted(horario.ensaios.values_list("data", flat=True))


def _pessoa(nome="Arthur"):
    return Pessoa.objects.create(nome=nome, sexo="M", data_nascimento=date(2008, 1, 1))


# ------------------------------------------------------------ geração da agenda


def test_horario_fixo_cria_as_proximas_4_semanas(terca):
    criados = gerar_agenda(terca, hoje=SEGUNDA)
    assert [e.data for e in criados] == [
        date(2026, 12, 15),
        date(2026, 12, 22),
        date(2026, 12, 29),
        date(2027, 1, 5),
    ]
    primeiro = criados[0]
    assert (primeiro.horario, primeiro.local, primeiro.horario_fixo) == (
        time(19, 30),
        "Galpão",
        terca,
    )


def test_rodar_de_novo_nao_duplica_e_vai_completando_com_o_tempo(terca):
    gerar_agenda(terca, hoje=SEGUNDA)
    assert gerar_agenda(terca, hoje=SEGUNDA) == []
    uma_semana_depois = gerar_agenda(terca, hoje=SEGUNDA + timedelta(days=7))
    assert [e.data for e in uma_semana_depois] == [date(2027, 1, 12)]


def test_ensaio_excluido_a_mao_nao_volta(terca):
    gerar_agenda(terca, hoje=SEGUNDA)
    terca.ensaios.get(data=date(2026, 12, 22)).delete()
    gerar_agenda(terca, hoje=SEGUNDA + timedelta(days=1))
    assert date(2026, 12, 22) not in _datas(terca)


def test_respeita_ensaio_ja_criado_a_mao_no_mesmo_dia(terca, juvenil):
    manual = Ensaio.objects.create(data=date(2026, 12, 15), invernada=juvenil, local="Praça")
    gerar_agenda(terca, hoje=SEGUNDA)
    assert Ensaio.objects.filter(data=date(2026, 12, 15), invernada=juvenil).get() == manual


def test_comando_do_agendador(terca):
    call_command("gerar_ensaios")
    assert terca.ensaios.count() in (4, 5)  # 5 quando hoje já é terça


# ------------------------------------------------------------ editar e excluir horário


def test_editar_horario_no_mesmo_dia_atualiza_os_futuros_e_mantem_cancelamentos(terca):
    gerar_agenda(terca, hoje=SEGUNDA)
    feriado = terca.ensaios.get(data=date(2026, 12, 29))
    feriado.is_realizado = False
    feriado.save()

    terca.horario, terca.local = time(20, 0), "Salão"
    terca.save()
    reprogramar(terca, DiaSemana.TERCA, hoje=SEGUNDA)

    assert set(terca.ensaios.values_list("horario", "local")) == {(time(20, 0), "Salão")}
    feriado.refresh_from_db()
    assert feriado.is_realizado is False


def test_trocar_o_dia_move_os_futuros_sem_aviso_de_falta(terca):
    gerar_agenda(terca, hoje=SEGUNDA)
    com_aviso = terca.ensaios.get(data=date(2026, 12, 22))
    Falta.objects.create(ensaio=com_aviso, pessoa=_pessoa(), is_avisou=True)

    terca.dia_semana = DiaSemana.QUINTA
    terca.save()
    reprogramar(terca, DiaSemana.TERCA, hoje=SEGUNDA)

    assert _datas(terca) == [
        date(2026, 12, 17),
        date(2026, 12, 22),  # ficou: alguém já tinha avisado que ia faltar
        date(2026, 12, 24),
        date(2026, 12, 31),
        date(2027, 1, 7),
    ]


def test_excluir_horario_tira_da_agenda_so_os_futuros_sem_registro(terca, juvenil):
    passado = Ensaio.objects.create(data=date(2026, 12, 8), invernada=juvenil, horario_fixo=terca)
    gerar_agenda(terca, hoje=SEGUNDA)
    com_aviso = terca.ensaios.get(data=date(2026, 12, 22))
    Falta.objects.create(ensaio=com_aviso, pessoa=_pessoa(), is_avisou=True)

    assert remover_horario(terca, hoje=SEGUNDA) == 3
    restantes = Ensaio.objects.filter(invernada=juvenil).order_by("data")
    assert list(restantes) == [passado, com_aviso]
    assert all(e.horario_fixo is None for e in restantes)


# ------------------------------------------------------------ falta avisada antes


def _ensaio_amanha(juvenil, **extra):
    amanha = timezone.localdate() + timedelta(days=1)
    return Ensaio.objects.create(data=amanha, invernada=juvenil, **extra)


def test_antes_do_ensaio_so_registra_quem_avisou(juvenil):
    ensaio = _ensaio_amanha(juvenil)
    pessoa = _pessoa()
    with pytest.raises(ValidationError, match="avisou"):
        Falta(ensaio=ensaio, pessoa=pessoa, is_avisou=False).full_clean()
    Falta(ensaio=ensaio, pessoa=pessoa, is_avisou=True).full_clean()


def test_chamada_de_ensaio_futuro_recusa_falta_sem_aviso(client, juvenil):
    ensaio = _ensaio_amanha(juvenil)
    pessoa = _pessoa()
    url = reverse("ensaios:marcar", args=[ensaio.pk, pessoa.pk])

    resposta = client.post(url, {"estado": "faltou"})
    assert resposta.status_code == 204
    assert not Falta.objects.exists()

    client.post(url, {"estado": "avisou"})
    assert Falta.objects.get().is_avisou is True


def test_nao_muda_para_o_futuro_ensaio_com_falta_sem_aviso(juvenil):
    ensaio = Ensaio.objects.create(data=date(2026, 12, 1), invernada=juvenil)
    Falta.objects.create(ensaio=ensaio, pessoa=_pessoa())
    futuro = timezone.localdate() + timedelta(days=3)
    form = EnsaioForm(
        data={"data": futuro.isoformat(), "invernada": juvenil.pk, "is_realizado": "on"},
        instance=ensaio,
    )
    assert not form.is_valid()
    assert "data" in form.errors


# ------------------------------------------------------------ telas


def test_lista_separa_proximos_e_passados(client, juvenil):
    hoje = timezone.localdate()
    passado = Ensaio.objects.create(data=hoje - timedelta(days=2), invernada=juvenil)
    de_hoje = Ensaio.objects.create(data=hoje, invernada=juvenil)
    futuro = Ensaio.objects.create(data=hoje + timedelta(days=5), invernada=juvenil)
    contexto = client.get(reverse("ensaios:lista")).context
    assert list(contexto["proximos"]) == [de_hoje, futuro]
    assert list(contexto["passados"]) == [passado]


def test_marcar_ensaio_futuro_ja_vem_com_o_horario_fixo(client, juvenil):
    amanha = timezone.localdate() + timedelta(days=1)
    HorarioEnsaio.objects.create(
        invernada=juvenil, dia_semana=amanha.weekday(), horario=time(19, 30), local="Galpão"
    )
    client.post(reverse("ensaios:abrir"), {"data": amanha.isoformat(), "invernada": juvenil.pk})
    ensaio = Ensaio.objects.get(data=amanha)
    assert (ensaio.horario, ensaio.local) == (time(19, 30), "Galpão")


def test_chamada_do_ensaio_futuro_so_tem_vai_e_avisou(client, juvenil):
    ensaio = _ensaio_amanha(juvenil, horario=time(19, 30))
    pessoa = _pessoa()
    pessoa.pessoas_invernada.create(invernada=juvenil, is_principal=True)
    html = client.get(reverse("ensaios:chamada", args=[ensaio.pk])).text
    assert "Ensaio agendado" in html
    assert "✅ Vai" in html and "📣 Avisou" in html
    assert "😢 Faltou" not in html
    assert "Aviso para o grupo do WhatsApp" in html


def test_painel_mostra_o_proximo_ensaio(client, juvenil):
    _ensaio_amanha(juvenil, horario=time(19, 30), local="Galpão")
    html = client.get(reverse("core:painel")).text
    assert "Próximo ensaio:" in html
    assert "19h30" in html


def test_cadastrar_horario_pelas_configuracoes_ja_monta_a_agenda(client, juvenil):
    resposta = client.post(
        reverse("ensaios:horario_criar"),
        {"invernada": juvenil.pk, "dia_semana": DiaSemana.SABADO, "horario": "15:00"},
    )
    assert resposta.status_code == 302
    horario = HorarioEnsaio.objects.get()
    assert horario.ensaios.count() >= 4
    assert "Sábado · 15h" in client.get(reverse("core:configuracoes")).text


def test_mesmo_dia_da_semana_duas_vezes_nao_pode(client, terca, juvenil):
    resposta = client.post(
        reverse("ensaios:horario_criar"),
        {"invernada": juvenil.pk, "dia_semana": DiaSemana.TERCA, "horario": "08:00"},
    )
    assert resposta.status_code == 200
    assert HorarioEnsaio.objects.count() == 1


def test_editar_e_excluir_horario_pela_tela(client, terca):
    hoje = timezone.localdate()
    gerar_agenda(terca, hoje=hoje)
    client.post(
        reverse("ensaios:horario_editar", args=[terca.pk]),
        {"invernada": terca.invernada_id, "dia_semana": DiaSemana.TERCA, "horario": "20:15"},
    )
    futuros = terca.ensaios.filter(data__gt=hoje)
    assert set(futuros.values_list("horario", flat=True)) == {time(20, 15)}

    client.post(reverse("ensaios:horario_excluir", args=[terca.pk]))
    assert not HorarioEnsaio.objects.exists()
    assert not Ensaio.objects.filter(data__gt=hoje).exists()


# ------------------------------------------------------------ aviso do WhatsApp


def test_aviso_do_whatsapp(juvenil):
    ensaio = Ensaio.objects.create(
        data=date(2026, 12, 15), invernada=juvenil, horario=time(19, 30), local="Galpão"
    )
    Falta.objects.create(ensaio=ensaio, pessoa=_pessoa("Arthur"), is_avisou=True, motivo="prova")
    assert aviso_whatsapp(ensaio) == (
        "*Ensaio da Juvenil*\n"
        "Terça-feira, 15/12 às 19h30\n"
        "Local: Galpão\n"
        "\n"
        "Já avisaram que não vão:\n"
        "• Arthur (prova)"
    )


def test_aviso_do_whatsapp_de_ensaio_cancelado(juvenil):
    ensaio = Ensaio.objects.create(
        data=date(2026, 12, 15), invernada=juvenil, is_realizado=False, observacao="Feriado"
    )
    assert aviso_whatsapp(ensaio) == (
        "*Ensaio da Juvenil cancelado*\nTerça-feira, 15/12\nObs.: Feriado"
    )


def test_aviso_do_whatsapp_sem_emoji(juvenil):
    """O WhatsApp do Windows estraga caracteres fora do plano básico (emojis) vindos do link."""
    ensaio = Ensaio.objects.create(
        data=date(2026, 12, 15), invernada=juvenil, local="Galpão", observacao="Levar a pilcha"
    )
    Falta.objects.create(ensaio=ensaio, pessoa=_pessoa("Arthur"), is_avisou=True)
    assert all(ord(c) <= 0xFFFF for c in aviso_whatsapp(ensaio))

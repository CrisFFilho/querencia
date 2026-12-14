from core.forms import EstiloModelForm

from .models import Momento, Musica


class MusicaForm(EstiloModelForm):
    class Meta:
        model = Musica
        fields = ["descricao", "invernada"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["descricao"].widget.attrs["placeholder"] = "Pezinho, Balaio, Chimarrita…"
        self.fields["invernada"].empty_label = "🌈 Mais de uma invernada"


class MomentoForm(EstiloModelForm):
    class Meta:
        model = Momento
        fields = ["descricao"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["descricao"].widget.attrs["placeholder"] = "Entrada, roda, sarandeio, final…"

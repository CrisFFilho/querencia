from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import ConfiguracaoMensalidade, Mensalidade, MensalidadePessoa, ValorMensalidade

admin.site.register(ConfiguracaoMensalidade, SimpleHistoryAdmin)

admin.site.register(Mensalidade, SimpleHistoryAdmin)

admin.site.register(MensalidadePessoa, SimpleHistoryAdmin)

admin.site.register(ValorMensalidade, SimpleHistoryAdmin)

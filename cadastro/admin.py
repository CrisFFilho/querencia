from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Funcao, Invernada, Pessoa, PessoaFuncao, PessoaInvernada, PessoaResponsavel

admin.site.register(Funcao, SimpleHistoryAdmin)

admin.site.register(Invernada, SimpleHistoryAdmin)

admin.site.register(Pessoa, SimpleHistoryAdmin)

admin.site.register(PessoaFuncao, SimpleHistoryAdmin)

admin.site.register(PessoaInvernada, SimpleHistoryAdmin)

admin.site.register(PessoaResponsavel, SimpleHistoryAdmin)

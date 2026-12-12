from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Evento, PessoaEvento

admin.site.register(Evento, SimpleHistoryAdmin)

admin.site.register(PessoaEvento, SimpleHistoryAdmin)

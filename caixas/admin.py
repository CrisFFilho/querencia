from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Caixa, Lancamento

admin.site.register(Caixa, SimpleHistoryAdmin)

admin.site.register(Lancamento, SimpleHistoryAdmin)

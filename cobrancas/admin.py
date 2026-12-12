from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Cobranca, Parcela

admin.site.register(Cobranca, SimpleHistoryAdmin)

admin.site.register(Parcela, SimpleHistoryAdmin)

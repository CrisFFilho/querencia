from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Ensaio, Falta

admin.site.register(Ensaio, SimpleHistoryAdmin)

admin.site.register(Falta, SimpleHistoryAdmin)

from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Musica, Posicao

admin.site.register(Musica, SimpleHistoryAdmin)
admin.site.register(Posicao, SimpleHistoryAdmin)

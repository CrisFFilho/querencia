from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import EmprestimoPilcha, Pilcha

admin.site.register(EmprestimoPilcha, SimpleHistoryAdmin)

admin.site.register(Pilcha, SimpleHistoryAdmin)

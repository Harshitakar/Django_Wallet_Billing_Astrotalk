from django.contrib import admin
from .models import BillingRecord, ConsultationSession

admin.site.register(ConsultationSession)
admin.site.register(BillingRecord)

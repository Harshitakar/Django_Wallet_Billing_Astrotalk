from django.contrib import admin
from .models import RechargeTransaction, Wallet

admin.site.register(Wallet)
admin.site.register(RechargeTransaction)

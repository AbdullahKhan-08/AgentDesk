from django.contrib import admin

from .models import AgentLog, Conversation, Message, PolicyDocument

admin.site.register(Conversation)
admin.site.register(Message)
admin.site.register(AgentLog)
admin.site.register(PolicyDocument)
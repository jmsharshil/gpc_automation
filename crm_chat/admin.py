from django.contrib import admin
from .models import Chat, Message, UserOpenAISetting, BusinessContextMemory, BusinessDocument, BusinessDocumentChunk,DocumentChunk,DocumentProcessing




@admin.register(Chat)
class ChatAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'owner', 'created_at', 'updated_at')
    search_fields = ('title', 'owner__username')




@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('id', 'chat', 'role', 'created_at')
    search_fields = ('content',)




@admin.register(UserOpenAISetting)
class UserOpenAISettingAdmin(admin.ModelAdmin):
    list_display = ('user', 'default_model', 'temperature', 'max_tokens')


@admin.register(BusinessContextMemory)
class BusinessContextMemoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'is_active', 'updated_by', 'updated_at')
    search_fields = ('title', 'content')
    list_filter = ('is_active',)


@admin.register(BusinessDocument)
class BusinessDocumentAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'business_memory', 'total_pages', 'total_chunks', 'uploaded_by', 'created_at')
    search_fields = ('name',)
    list_filter = ('business_memory',)


@admin.register(BusinessDocumentChunk)
class BusinessDocumentChunkAdmin(admin.ModelAdmin):
    list_display = ('id', 'business_document', 'chunk_index', 'page_number', 'char_count', 'created_at')
    search_fields = ('text',)
    list_filter = ('business_document',)

admin.site.register(DocumentChunk)
admin.site.register(DocumentProcessing)

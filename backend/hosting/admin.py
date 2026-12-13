from django.contrib import admin




from .models import DeployConfig, Deployment, Item, Project, Technology, Template, TemplateCategory

admin.site.register(TemplateCategory)
admin.site.register(Technology)
admin.site.register(Item)


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "technology", "template", "domain", "status")
    list_filter = ("status", "technology")
    search_fields = ("name", "domain")


@admin.register(Deployment)
class DeploymentAdmin(admin.ModelAdmin):
    list_display = ("project", "status", "date")
    list_filter = ("status",)


class DeployConfigInline(admin.StackedInline):
    model = DeployConfig
    can_delete = False


@admin.register(Template)
class TemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "technology")
    list_filter = ("category", "technology")
    search_fields = ("name",)
    inlines = [DeployConfigInline]

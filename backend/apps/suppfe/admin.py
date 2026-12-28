from django.contrib import admin

from apps.suppfe.persistence.models import (
    Defense,
    DefenseJury,
    Deliverable,
    Evaluation,
    Message,
    PlatformSettings,
    Project,
    ProjectMember,
    StaffProfile,
    StudentProfile,
    SupervisionRequest,
    Topic,
    User,
)


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "full_name", "role", "is_active", "is_staff", "created_at")
    list_filter = ("role", "is_active")
    search_fields = ("email", "full_name")


admin.site.register(StudentProfile)
admin.site.register(StaffProfile)
admin.site.register(Topic)
admin.site.register(Project)
admin.site.register(ProjectMember)
admin.site.register(SupervisionRequest)
admin.site.register(Deliverable)
admin.site.register(Message)
admin.site.register(Defense)
admin.site.register(DefenseJury)
admin.site.register(Evaluation)
admin.site.register(PlatformSettings)

"""exam_app/admin.py"""
from django.contrib import admin
from .models import Teacher, TestSession, MCQSubmission, DescriptiveSubmission


@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    list_display  = ('name', 'user', 'subject_specialisation', 'created_at')
    search_fields = ('name', 'user__username')


@admin.register(TestSession)
class TestSessionAdmin(admin.ModelAdmin):
    list_display  = ('session_id', 'standard', 'subject', 'mode', 'student_name',
                     'completed', 'created_at')
    list_filter   = ('standard', 'mode', 'completed')
    search_fields = ('session_id', 'subject', 'student_name', 'student_email')
    readonly_fields = ('session_id', 'created_at')


@admin.register(MCQSubmission)
class MCQSubmissionAdmin(admin.ModelAdmin):
    list_display  = ('session', 'score', 'correct_q', 'total_q', 'submitted_at')
    readonly_fields = ('submitted_at',)


@admin.register(DescriptiveSubmission)
class DescriptiveSubmissionAdmin(admin.ModelAdmin):
    list_display  = ('session', 'status', 'final_score', 'reviewed_by',
                     'submitted_at', 'verified_at')
    list_filter   = ('status',)
    readonly_fields = ('submitted_at', 'verification_token')

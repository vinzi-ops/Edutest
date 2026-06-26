"""
teacher_dashboard/forms.py

Simple form used on the submission detail page for a teacher to
confirm or override the engine's auto-computed score.
"""

from django import forms


class OverrideScoreForm(forms.Form):
    final_score = forms.FloatField(
        min_value=0,
        label='Final Score',
        widget=forms.NumberInput(attrs={'step': '0.5', 'class': 'td-input'}),
    )
    comment = forms.CharField(
        required=False,
        label='Comment for student (optional)',
        widget=forms.Textarea(attrs={'rows': 4, 'class': 'td-textarea'}),
    )

from django import forms

from .models import Course


class AllocationForm(forms.Form):
    min_team_size = forms.IntegerField(label='Minimum team size', min_value=1)
    max_team_size = forms.IntegerField(label='Maximum team size', min_value=1)

    def clean(self):
        cleaned_data = super().clean()
        minimum = cleaned_data.get('min_team_size')
        maximum = cleaned_data.get('max_team_size')
        if minimum is not None and maximum is not None and maximum < minimum:
            self.add_error('max_team_size', 'Maximum team size must be at least the minimum.')
        return cleaned_data


class CourseSettingsForm(forms.ModelForm):
    preference_deadline = forms.DateTimeField(
        label='Preference deadline',
        input_formats=['%Y-%m-%dT%H:%M:%S', '%Y-%m-%dT%H:%M'],
        widget=forms.DateTimeInput(
            format='%Y-%m-%dT%H:%M:%S', attrs={'type': 'datetime-local', 'step': '1'},
        ),
        help_text='A future deadline allows students to edit their choices.',
    )
    max_preferences = forms.IntegerField(label='Maximum preferences', min_value=1)

    class Meta:
        model = Course
        fields = ['preference_deadline', 'max_preferences']

    def clean_max_preferences(self):
        limit = self.cleaned_data['max_preferences']
        if self.instance.preferences.filter(rank__gt=limit).exists():
            raise forms.ValidationError(
                'The limit cannot be reduced to this value because a saved preference has a higher rank.'
            )
        return limit

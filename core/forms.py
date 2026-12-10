from django import forms
from django.core.validators import RegexValidator

single_line = RegexValidator(r'[\r\n\x00-\x1f\x7f]', inverse_match=True, code='control_characters')


class ContactForm(forms.Form):
    name = forms.CharField(max_length=200, strip=False, validators=[single_line])
    email = forms.EmailField(max_length=254)
    subject = forms.CharField(max_length=300, required=False, strip=False, validators=[single_line])
    message = forms.CharField(max_length=5000)
    website = forms.CharField(required=False, max_length=200)

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if not name:
            raise forms.ValidationError(self.fields['name'].error_messages['required'], code='required')
        return name

    def clean_subject(self):
        return self.cleaned_data['subject'].strip()

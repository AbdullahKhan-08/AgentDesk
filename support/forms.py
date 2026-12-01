from django import forms

from support.company_profile import sanitize_profile_name
from support.models import PolicyDocument


class PolicyDocumentUploadForm(forms.Form):
    doc_type = forms.ChoiceField(
        choices=PolicyDocument.DOC_TYPE_CHOICES,
        label="Type",
    )
    title = forms.CharField(max_length=200, label="Title")
    file = forms.FileField(
        label="PDF file",
        help_text="PDF only, max 10 MB and 100 pages.",
    )


class CompanyProfileForm(forms.Form):
    display_name = forms.CharField(
        max_length=60,
        required=True,
        label="Company display name",
    )
    agent_name = forms.CharField(
        max_length=60,
        required=True,
        label="Support agent name",
    )

    def clean_display_name(self) -> str:
        cleaned = sanitize_profile_name(self.cleaned_data.get("display_name"))
        if not cleaned:
            raise forms.ValidationError(
                "Enter a valid name (letters, digits, spaces, "
                "& . ' - only; max 60 characters).",
            )
        return cleaned

    def clean_agent_name(self) -> str:
        cleaned = sanitize_profile_name(self.cleaned_data.get("agent_name"))
        if not cleaned:
            raise forms.ValidationError(
                "Enter a valid agent name (letters, digits, spaces, "
                "& . ' - only; max 60 characters).",
            )
        return cleaned

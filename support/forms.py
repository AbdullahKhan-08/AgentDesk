from django import forms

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

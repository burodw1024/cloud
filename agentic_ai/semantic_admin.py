import json

from django.contrib import admin, messages
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import path

from .semantic_io import process, export_one


class TransferMixin:
    def get_urls(self):
        return [path('import-json/', self.admin_site.admin_view(self.import_json),
                     name='agentic_ai_semanticdataset_import')] + super().get_urls()

    @admin.action(description='Export semantic JSON', permissions=['configure'])
    def export_json(self, request, queryset):
        if not request.user.is_superuser:
            raise PermissionDenied
        payload = {'version': 1, 'datasets': [export_one(d) for d in queryset.select_related('tool')]}
        return JsonResponse(payload, json_dumps_params={'ensure_ascii': False, 'indent': 2},
                            headers={'Content-Disposition': 'attachment; filename="datasets.json"'})

    def import_json(self, request):
        if not request.user.is_superuser:
            raise PermissionDenied
        context = dict(self.admin_site.each_context(request), title='Import semantic JSON')
        if request.method == 'POST':
            try:
                token = request.POST.get('confirmation')
                if token is None:
                    upload = request.FILES.get('file')
                    if not upload or upload.size > 1048576:
                        raise ValueError('Select a JSON file up to 1 MiB.')
                    raw = upload.read().decode('utf-8-sig')
                else:
                    raw = request.POST.get('payload', '')
                changes, signature = process(raw, request.user.pk, token)
                if signature is None:
                    self.message_user(request, f'Saved {len(changes)} inactive drafts.')
                    return redirect('admin:agentic_ai_semanticdataset_changelist')
                context.update(payload=raw, confirmation=signature, changes=changes,
                               preview=json.dumps(changes, ensure_ascii=False, indent=2))
            except (ValueError, signing.BadSignature, IntegrityError, RecursionError) as exc:
                messages.error(request, str(exc) if isinstance(exc, ValueError)
                               else 'Invalid, conflicting or expired preview. Upload again.')
        return render(request, 'admin/agentic_ai/semanticdataset/import.html', context)

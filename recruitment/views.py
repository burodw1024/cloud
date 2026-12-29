from hashlib import sha256

from django.contrib import messages
from django.contrib.auth.decorators import permission_required
from django.db.models import Count
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .models import Application, Review, Vacancy
from .screen import passages, screen


@never_cache
@permission_required('recruitment.screen_cv', raise_exception=True)
@require_http_methods(['GET', 'POST'])
def board(request):
    jobs = Vacancy.objects.filter(owner=request.user)
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        criteria = list(dict.fromkeys(s.strip() for s in
                                      request.POST.get('criteria', '').splitlines() if s.strip()))
        if not 0 < len(title) <= 160 or not 0 < len(criteria) <= 20 or any(len(s)>250 for s in criteria):
            messages.error(request, 'Enter a title and 1–20 requirements of up to 250 characters each.')
        else:
            job = jobs.create(owner=request.user, title=title, requirements=criteria)
            return redirect('agentic_ai:vacancy', pk=job.pk)
    return render(request, 'recruitment/board.html', {
        'jobs': jobs.annotate(total=Count('applications')).order_by('-pk')})


def upload(job, file):
    if not file or file.size > 5_000_000:
        return 'Select a file up to 5 MB.', 400
    raw = file.read()
    digest = sha256(raw).hexdigest()
    if job.applications.filter(digest=digest).exists():
        return 'Duplicate skipped.', 200
    try:
        chunks = passages(raw, file.name)
    except Exception:
        # Parser exceptions can contain private document text.
        return 'Unreadable, scanned or oversized CV. Review manually.', 400
    method, evidence = screen(job.requirements, chunks)
    _, created = Application.objects.get_or_create(
        vacancy=job, digest=digest,
        defaults={'filename': file.name, 'method': method, 'evidence': evidence})
    return (method if created else 'Duplicate skipped.'), 200


@never_cache
@permission_required('recruitment.screen_cv', raise_exception=True)
@require_http_methods(['GET', 'POST'])
def vacancy(request, pk):
    job = get_object_or_404(Vacancy, pk=pk, owner=request.user)
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'upload':
            message, status = upload(job, request.FILES.get('cv'))
            return JsonResponse({'message': message}, status=status)
        if action == 'delete':
            job.delete()
            return redirect('agentic_ai:recruitment')
        if action != 'review' or request.POST.get('decision') not in Review.STATES:
            return HttpResponseBadRequest()
        application = get_object_or_404(job.applications, pk=request.POST.get('application'))
        note = request.POST.get('note', '').strip()
        if not 0 < len(note) <= 500:
            return HttpResponseBadRequest()
        application.reviews.create(reviewer=request.user, decision=request.POST['decision'], note=note)
        return redirect('agentic_ai:vacancy', pk=pk)
    return render(request, 'recruitment/board.html', {
        'job': job, 'states': Review.STATES,
        'applications': job.applications.prefetch_related('reviews').order_by('-pk')})

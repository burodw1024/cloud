from hashlib import sha256

from django.contrib import messages
from django.contrib.auth.decorators import permission_required
from django.db.models import Count, OuterRef, Subquery
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .assistant import analyze, matches, terms_for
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
        'metrics': metrics(Application.objects.filter(vacancy__owner=request.user)),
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
    apps = job.applications.prefetch_related('reviews').order_by('-pk')
    context = {'job': job, 'states': Review.STATES, 'applications': apps}
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'upload':
            message, status = upload(job, request.FILES.get('cv'))
            return JsonResponse({'message': message}, status=status)
        if action == 'delete':
            job.delete()
            return redirect('agentic_ai:recruitment')
        if action in ('search', 'compare'):
            return explore(request, context, action)
        key = request.POST.get('application', '')
        if not key.isascii() or not key.isdecimal() or len(key) > 18:
            return HttpResponseBadRequest()
        application = get_object_or_404(job.applications, pk=key)
        if action == 'analyze':
            draft = analyze(application)
            if application.analysis and not draft['facts'] and not draft['generated']:
                messages.warning(request, 'No model result returned. Previous analysis retained.')
                return redirect('agentic_ai:vacancy', pk=pk)
            application.analysis = draft
            application.save(update_fields=['analysis'])
            response = redirect('agentic_ai:vacancy', pk=pk)
            response['Location'] += f'#cv-{key}'
            return response
        if action != 'review' or request.POST.get('decision') not in Review.STATES:
            return HttpResponseBadRequest()
        note = request.POST.get('note', '').strip()
        if not 0 < len(note) <= 500:
            return HttpResponseBadRequest()
        application.reviews.create(reviewer=request.user, decision=request.POST['decision'], note=note)
        return redirect('agentic_ai:vacancy', pk=pk)
    context['metrics'] = metrics(job.applications.all())
    return render(request, 'recruitment/board.html', context)


def metrics(apps):
    latest = Review.objects.filter(application_id=OuterRef('pk')).order_by('-pk')
    counts = dict(apps.annotate(state=Subquery(latest.values('decision')[:1]))
                  .order_by().values_list('state').annotate(n=Count('pk')))
    return {'Applications': sum(counts.values()),
            'Pending': counts.get(None, 0) + counts.get('Reopen', 0),
            'Shortlisted': counts.get('Shortlist', 0),
            'On hold': counts.get('Hold', 0), 'Declined': counts.get('Decline', 0)}


def explore(request, context, action):
    apps = context['applications']
    if action == 'compare':
        ids = request.POST.getlist('selected')
        if not 2 <= len(ids) <= 4 or any(not i.isascii() or not i.isdecimal() or len(i) > 18 for i in ids):
            messages.error(request, 'Choose two to four applications.')
            return redirect('agentic_ai:vacancy', pk=context['job'].pk)
        selected = list(apps.filter(pk__in=ids))
        if len(selected) != len(ids):
            return HttpResponseBadRequest()
        context['selected'] = selected
        context['comparison'] = zip(context['job'].requirements,
                                    zip(*(app.evidence for app in selected)))
    else:
        query = request.POST.get('query', '').strip()
        previous = request.POST.getlist('term')
        if not 0 < len(query) <= 300 or len(previous) > 20 or any(len(t) > 300 for t in previous):
            return HttpResponseBadRequest()
        terms = list(dict.fromkeys(previous + terms_for(query)))
        if not terms or len(terms) > 20:
            messages.error(request, 'Try a specific skill or reset the search. Limit 20 terms.')
            return redirect('agentic_ai:vacancy', pk=context['job'].pk)
        context.update(terms=terms, query=query, applications=[a for a in apps if matches(a, terms)])
    context['metrics'] = metrics(context['job'].applications.all())
    return render(request, 'recruitment/board.html', context)

"""Preview and materialize BURO roster rules through existing access models."""
import csv
import hashlib
import io
import json

from django.contrib.auth import get_user_model
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction, IntegrityError
from django.db.models import Q
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from . import policy_builder as builder
from .access_admin import policy_state, record_event, tool_policy_state
from .mcp_gateway import _authorized_names
from .models import AgentTool, LoanBranch, LoanAccessPolicy, UserToolAccess, LoanAccessEvent
from .share_channels import outbound_tool_names, is_twilio_delivery_tool

PERSON = 'username division department designation'
RULE = PERSON + ' tools branches'
SALT = 'agentic_ai.policy_board.v1'


def parse(raw, fields):
    reader = csv.reader(io.StringIO(raw, newline=''), strict=True)
    header = fields.split()
    if next(reader, []) != header:
        raise ValueError('Expected CSV headers ' + ','.join(header))
    result = []
    for values in reader:
        if not values:
            continue
        if len(values) != len(header) or any(len(v) > 2000 or '\x00' in v for v in values):
            raise ValueError(f'Invalid columns at line {reader.line_num}')
        result.append(dict(zip(header, (v.strip() for v in values))))
    if not 1 <= len(result) <= 100:
        raise ValueError('Use 1 to 100 rows per file.')
    return result


def selection(value, choices):
    if value == 'NONE':
        return []
    items = [v.strip() for v in value.split('|')]
    if not all(items) or len(set(items)) != len(items) or set(items) - choices.keys():
        raise ValueError(f'Unknown, paused or duplicate selection in {value}')
    return sorted(items)


def inventory():
    excluded = outbound_tool_names()
    return {t.name: t for t in AgentTool.objects.select_related('module').filter(is_active=True)
            if (not t.module_id or t.module.is_active) and t.name not in excluded
            and not is_twilio_delivery_tool(t.name)}


def plan(data, actor):
    if 'builder' in data:
        tools = inventory()
        users, label, names, codes = builder.resolve(data['builder'], tools)
        return build_changes([(u, {'username':u.username, 'audience':label}, names, codes)
                              for u in users], actor, tools)

    people = parse(data['people'], PERSON)
    rules = parse(data['rules'], RULE)
    tools = inventory()
    branches = {b.code: b for b in builder.directory()}
    names = [p['username'] for p in people]
    if len(set(names)) != len(names) or any(not all(p.values()) for p in people):
        raise ValueError('Complete every roster field and use each username once.')
    users = {u.username: u for u in get_user_model().objects.select_for_update().filter(
        username__in=names).order_by('pk')}
    used, changes = set(), []
    for p in people:
        name = p['username']
        u = users.get(name)
        if not u or u.is_superuser or u.is_staff or not u.is_active or u.pk == actor.pk:
            raise ValueError(f'{name} must be an active non-staff account.')
        matches = [i for i, r in enumerate(rules) if any(r[k] for k in p)
                   and all(not r[k] or r[k] == v for k, v in p.items())]
        if len(matches) != 1:
            raise ValueError(f'{name} needs exactly one matching rule. Found {len(matches)}.')
        used.update(matches)
        rule = rules[matches[0]]
        selected = selection(rule['tools'], tools)
        codes = selection(rule['branches'], branches)
        changes.append((u, p, selected, codes))
    if len(used) != len(rules):
        raise ValueError('Remove unused rules. Every rule must match a roster entry.')
    return build_changes(changes, actor, tools)


def build_changes(assignments, actor, tools):
    changes = []
    branches = {b.code:b for b in builder.directory()}
    locked = {u.pk:u for u in builder.accounts().select_for_update().filter(
        pk__in=[item[0].pk for item in assignments]).order_by('pk')}
    for subject, p, selected, codes in assignments:
        u = locked.get(subject.pk)
        name = p['username']
        if not u or u.username != name or u.pk == actor.pk or set(codes)-branches.keys():
            raise ValueError('Directory changed. Preview again.')
        if codes and (not selected or any(tools[n].loan_access_mode != 'UI' for n in selected)):
            raise ValueError(f'{name} needs only User Access (UI) tools for branch limits.')
        if any(tools[n].loan_access_mode == 'UI' for n in selected) and not codes:
            raise ValueError(f'{name} needs explicit branches for UI tools.')
        loan = LoanAccessPolicy.objects.select_for_update().filter(user=u).first()
        direct = UserToolAccess.objects.select_for_update().filter(user=u).first()
        before = policy_state(loan)
        before['tool_access'] = tool_policy_state(u.pk)
        expiry = min((x.expires_at for x in (loan, direct) if x and x.expires_at), default=None)
        if expiry and expiry <= timezone.now() and selected:
            raise ValueError(f'Review expired access for {name} individually first.')
        after = dict(roster=p, tools=selected, branches=codes, expires=str(expiry or ''),
                     tool_config=[(tools[n].pk, tools[n].module_id, tools[n].loan_access_mode,
                                   tools[n].semantic_policy, tools[n].requires_loan_scope) for n in selected],
                     branch_ids=[branches[c].pk for c in codes])
        review = dict(versions=[str(x.updated_at) if x else None for x in (loan,direct)], person=p, uid=u.pk, before=before, current=sorted(_authorized_names(u)), after=after)
        changes.append((review, u, expiry))
    return changes


@transaction.atomic
def process(actor, data, expected=None):
    changes = plan(data, actor)
    if 'builder' in data:
        spec = data['builder']
        if spec['target']=='default' or (spec['target']!='user' and not spec['replace']):
            if any(any(v is not None for v in review['versions']) for review,_,_ in changes):
                raise ValueError('An individual policy was added. Preview again.')
    rows = [c[0] for c in changes]
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    if expected is None:
        return rows, signing.dumps([actor.pk, data, digest], salt=SALT, compress=True)
    if digest != expected:
        raise ValueError('Access changed. Preview again.')
    for review, u, expiry in changes:
        after = review['after']
        loan, _ = LoanAccessPolicy.objects.update_or_create(user=u, defaults=dict(
            updated_by=actor, expires_at=expiry, mode='SELECTED' if after['branches'] else 'NONE'))
        loan.zones.clear()
        loan.branches.set(after['branch_ids'])
        direct, _ = UserToolAccess.objects.update_or_create(user=u, defaults={'expires_at': expiry})
        direct.tools.set([t[0] for t in after['tool_config']])
        state = policy_state(loan)
        state.update(tool_access=tool_policy_state(u.pk), roster=review['person'])
        if 'builder' in data:
            state['assignment'] = data['builder']
            record_event(actor, u, 'board_policy', data['reason'], review['before'], state)
            continue
        record_event(actor, u, 'roster_policy', data['reason'], review['before'], state)


@never_cache
@csrf_protect
@require_http_methods(['GET', 'POST'])
def policy_board(request):
    actor = request.user
    if not actor.is_active or not (actor.is_superuser or (actor.is_staff and actor.has_perms(
            ['agentic_ai.manage_loan_access', 'agentic_ai.view_usertoolaccess']))):
        raise PermissionDenied
    ctx = {}
    if actor.is_superuser:
        ctx.update(builder.options())
        if request.GET.get('reuse','').isdigit() and len(request.GET['reuse']) <= 18:
            preset = LoanAccessEvent.objects.filter(action='board_template',pk=int(request.GET['reuse'])).first()
            if preset:
                ctx['preset'] = preset.after['policy']
    if request.method == 'POST':
        if not actor.is_superuser:
            raise PermissionDenied
        try:
            if 'ticket' in request.POST:
                uid, data, digest = signing.loads(request.POST['ticket'], salt=SALT, max_age=600)
                if uid != actor.pk:
                    raise PermissionDenied
                process(actor, data, digest)
                return HttpResponseRedirect(request.path + "#directory")
            data = {'reason': request.POST.get('reason', '').strip()}
            if not 8 <= len(data['reason']) <= 500:
                raise ValueError('Enter an approval reason of 8–500 characters.')
            if 'target' in request.POST:
                data['builder'] = builder.read_form(request.POST)
                ctx['preset'] = data['builder']
                if request.POST.get('save') == 'yes':
                    builder.validate_access(data['builder'], inventory())
                    template = dict(data['builder'], target='user', replace=False)
                    template.pop('filters', None)
                    template.pop('pk', None)
                    record_event(actor, None, 'board_template', data['reason'], {}, {'policy':template})
                    return HttpResponseRedirect(request.path + '#builder')
            for key in (() if 'builder' in data else ('people', 'rules')):
                upload = request.FILES.get(key)
                if not upload or upload.size > 65536:
                    raise ValueError('Select both UTF-8 CSV files, up to 64 KB each.')
                data[key] = upload.read().decode('utf-8-sig')
            ctx['preview'], ctx['ticket'] = process(actor, data)
            ctx['reason'] = data['reason']
        except (signing.BadSignature, IntegrityError, csv.Error, UnicodeError):
            ctx['error'] = 'Invalid or expired preview, conflicting change or invalid CSV. Preview again.'
        except ValueError as exc:
            ctx['error'] = str(exc)
    q = request.GET.get('q', '').strip()[:100]
    users = get_user_model().objects.filter(Q(username__icontains=q) | Q(first_name__icontains=q)
            | Q(last_name__icontains=q) | Q(groups__name__icontains=q)).distinct().order_by('username')
    page = Paginator(users.prefetch_related('groups'), 20).get_page(request.GET.get('page'))
    tools = inventory()
    rows = []
    for u in page:
        allowed = _authorized_names(u)
        modules = {}
        for n, t in tools.items():
            modules.setdefault(t.module.name if t.module_id else 'General', []).append((n, n in allowed))
        policy = LoanAccessPolicy.objects.filter(user=u).first()
        event = LoanAccessEvent.objects.filter(subject=u, action="roster_policy").first()
        rows.append(dict(account=u, roster=event.after.get('roster') if event else None, modules=modules, count=len(allowed), scope=policy_state(policy),
                         expired=policy and policy.expires_at and policy.expires_at <= timezone.now(),
                         direct=tool_policy_state(u.pk)))
    ctx.update(rows=rows, page=page, q=q, tools=tools, root=actor.is_superuser)
    return render(request, 'agentic_ai/policy_board.html', ctx)

"""Resolve a reviewed assignment against the current directory, on preview and apply."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from .models import LoanAccessEvent, LoanBranch, LoanAccessPolicy, UserToolAccess

FIELDS = ('division', 'department', 'designation')
TARGETS = ('user', 'group', 'roster', 'default')
SCOPES = ('division', 'zone', 'area', 'branch')


def accounts():
    return get_user_model().objects.filter(is_active=True, is_staff=False, is_superuser=False)


def profiles():
    latest = {}
    for uid, after in LoanAccessEvent.objects.filter(
            action='roster_policy', subject__isnull=False).order_by('subject_id', '-pk').values_list(
                'subject_id', 'after').iterator():
        latest.setdefault(uid, after.get('roster', {}))
    return latest


def directory():
    return LoanBranch.objects.active_hierarchy(require_complete=False).select_related('zone')


def geography(b):
    return {'division': b.zone.division_code, 'zone': b.zone.code,
            'area': b.area_code, 'branch': b.code}


def options():
    roster = profiles()
    attrs = [(k, sorted({p[k] for p in roster.values() if p.get(k)})) for k in FIELDS]
    choices = {k: {} for k in SCOPES}
    for b in directory():
        for key, label in zip(SCOPES, (b.zone.division_name, b.zone.name, b.area_name, b.name)):
            code = geography(b)[key]
            if code:
                choices[key][code] = label
    return dict(people=accounts().order_by('username'), groups=Group.objects.order_by('name'),
                attributes=attrs, locations=[(k, sorted(d.items())) for k,d in choices.items()],
                presets=LoanAccessEvent.objects.filter(action='board_template')[:20])


def read_form(post):
    target = post.get('target')
    if target not in TARGETS:
        raise ValueError('Choose a policy audience.')
    form = dict(target=target, effect=post.get('effect'), scope=post.get('scope'),
                tools=sorted(set(post.getlist('tools'))), replace=post.get('replace')=='yes')
    if post.get('save') == 'yes':
        target = 'template'
    if target in ('user', 'group'):
        value = post.get(target, '')
        if not value.isascii() or not value.isdigit() or len(value)>18:
            raise ValueError('Select an account or group.')
        form['pk'] = int(value)
    if target == 'roster':
        form['filters'] = {k:post[k] for k in FIELDS if post.get(k)}
        if not form['filters']:
            raise ValueError('Choose at least one roster attribute.')
    if form['scope'] not in (*SCOPES, 'none'):
        raise ValueError('Choose the data scope.')
    form['codes'] = sorted(set(post.getlist('geo_'+form['scope'])))
    return form


def resolve(form, tools):
    target = form['target']
    users = accounts()
    label = target.title()
    if target == 'user':
        users = users.filter(pk=form['pk'])
    elif target == 'group':
        group = Group.objects.filter(pk=form['pk']).first()
        if not group:
            raise ValueError('Group no longer available.')
        users = users.filter(groups=group)
        label += ' / ' + group.name
    elif target == 'roster':
        filters = form['filters']
        users = users.filter(pk__in=[uid for uid,p in profiles().items()
                             if all(p.get(k)==v for k,v in filters.items())])
        label += ' / ' + ' / '.join(filters.values())
    elif target != 'default':
        raise ValueError('Unknown audience.')
    if target == 'default' or (target != 'user' and not form['replace']):
        users = users.filter(tool_access_policy__isnull=True, loan_access_policy__isnull=True)
    users = list(users.order_by('pk')[:101])
    if not 1 <= len(users) <= 100:
        raise ValueError('Select 1–100 eligible accounts. Check existing policies or narrow the audience.')
    names, branches = validate_access(form, tools)
    return users, label, names, branches


def validate_access(form, tools):
    names, codes, level = form['tools'], form['codes'], form['scope']
    if form['effect']=='deny':
        if names or level!='none' or codes:
            raise ValueError('Clear tools and scope to deny access.')
    elif form['effect']!='allow' or not names or any(n not in tools for n in names):
        raise ValueError('Choose available tools or explicitly deny access.')
    branches = []
    if level != 'none':
        chosen = set(codes)
        found = set()
        for b in directory():
            key = geography(b)[level]
            if key and key in chosen:
                found.add(key)
                branches.append(b.code)
        if not chosen or found != chosen:
            raise ValueError('Select valid active locations.')
    elif codes:
        raise ValueError('Unexpected location selection.')
    if any((tools[n].loan_access_mode == 'UI') != bool(branches) for n in names):
        raise ValueError('Use active locations for UI tools only. Other tools require no User Access branches.')
    return names, sorted(branches)

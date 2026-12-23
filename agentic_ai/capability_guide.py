"""Read-only question discovery from the workspace and approved report catalog."""
import logging
import re


def guide(user, module, query, target=None):
    match = re.fullmatch(r'Help me with\s+(.+?)\.?', query, re.I)
    if target is None and not match:
        return None
    from .workspace import workspace_context
    from .mcp_gateway import gateway_enabled

    workspace = workspace_context(user, module)
    section = workspace.get('selected_module')
    tools = workspace['capabilities']
    whole = target == '@module' and bool(section)
    if target is None:
        title = match[1].casefold()
        whole = bool(section and section['name'].casefold() == title)
        if not whole:
            tools = [t for t in tools if t['title'].casefold() == title]
            if not tools:
                return None
    elif not whole:
        tools = [t for t in tools if t['name'] == target and target != '@module']
    if not tools:
        return dict(ok=False, tool_executed=False, answer='This section is unavailable.')

    label = section['name'] if whole else tools[0]['title']
    questions = {}
    def add(value):
        value = ' '.join(value.split())
        if value and not re.match(r'^help me with\b', value, re.I):
            questions.setdefault(value.casefold(), value)

    partial = False
    if gateway_enabled():
        from .mcp_gateway import _authorized_names
        from .semantic import catalog
        from .semantic_engine import allowed_policies
        from .query_clarification import examples

        names = {t['name'] for t in tools} & _authorized_names(user)
        datasets = catalog(names)
        policies = allowed_policies(user, names, datasets)
        for name, operation, question in examples(user, names, policies, datasets):
            if name in names or (whole and not name and operation == module):
                add(question)
        titles = {t['name']: t['title'] for t in tools if t['name'] in names
                  and t['name'] not in policies and not t.get('requires_approval')}
        if titles:
            try:
                for question in live_questions(user, titles):
                    add(question)
            except Exception as exc:
                partial = True
                logging.getLogger(__name__).warning('Guide discovery unavailable: %s', type(exc).__name__)
    else:
        for tool in tools:
            add(tool['example'])

    items = list(questions.values())
    if items:
        intro = f'{label} — choose a question, edit the details, then ask.'
        if any('[' in q for q in items):
            intro += ' Replace bracketed values with your own details.'
        if partial:
            intro += ' Live examples are unavailable. Showing saved examples.'
        answer = intro + '\n\n' + '\n'.join(f'{i}. {q}' for i, q in enumerate(items, 1))
    else:
        answer = f'{label} — no example questions are available for your access yet.'
        if partial:
            answer += ' Live discovery is temporarily unavailable.'
        if not whole and tools[0]['description']:
            answer += '\n' + tools[0]['description']
    return dict(ok=True, kind='capability_guide', tool_executed=False,
                answer=answer, questions=items)


def schema_questions(tool, title):
    """Only suggest explicit read operations. Never invent parameter values."""
    hints = getattr(tool, 'annotations', None)
    if not hints or hints.readOnlyHint is not True or hints.destructiveHint is True:
        return
    schema = tool.inputSchema
    if not isinstance(schema, dict) or schema.get('type') != 'object':
        return
    props = schema.get('properties', {})
    required = schema.get('required', [])
    if not isinstance(props, dict) or not isinstance(required, list):
        return
    if any(key in schema for key in ('oneOf', 'anyOf', 'allOf', '$ref', 'if')):
        return
    if any(not isinstance(k, str) or k not in props or
           not re.fullmatch(r'[\w-]{1,60}', k) or
           re.search('secret|password|token|auth|api.?key|signature|scope', k, re.I)
           for k in required):
        return
    operation = props.get('operation', {})
    if not isinstance(operation, dict):
        return
    options = operation.get('enum', [])
    if 'const' in operation:
        options = [operation['const']]
    if not isinstance(options, list):
        return
    if not options and 'operation' in required:
        return
    fields = [k for k in required if k != 'operation']
    suffix = ' with ' + ', '.join(f'{k}=[{k}]' for k in fields) if fields else ''
    for option in options[:30] or ['']:
        if not isinstance(option, str) or (option and not re.fullmatch(r'[\w .-]{1,90}', option)):
            continue
        label = option.replace('_', ' ').replace('-', ' ')
        yield f'Show {title}' + (f' — {label}' if label else '') + suffix + '.'


def live_questions(user, titles):
    from asgiref.sync import async_to_sync
    from .mcp_gateway import discover_gateway, load_config, get_setting, _authorized_names
    from .loan_access import strip_server_authorization, own_access_summary
    from .business_question_help import savings_question_help
    from .loan_question_help import loan_question_help
    from .models import AgentTool

    config = load_config()
    config['request_timeout'] = min(5, config['request_timeout'])
    discovered = async_to_sync(discover_gateway)(config)
    # Recheck access after network I/O. Governed reports use policy examples only.
    permitted = set(AgentTool.objects.filter(
        name__in=set(titles) & _authorized_names(user), is_active=True,
        requires_approval=False, semantic_policy__isnull=True
    ).values_list('name', flat=True))
    tools = strip_server_authorization([t for t in discovered if t.name in permitted])
    tools = [t for t in tools if not t.annotations or (
        t.annotations.destructiveHint is not True and t.annotations.readOnlyHint is not False)]
    reports = {v.strip() for v in get_setting(
        'MCP_REPORT_PROJECTION_TOOLS', 'loan-due-report').split(',') if v.strip()}
    groups, sources = savings_question_help(tools)
    loan = loan_question_help(tools, reports, own_access_summary(user))
    covered = set(sources) | set(loan['help_tools'])
    for group in groups + loan['question_groups']:
        yield from group['questions']
    for tool in tools:
        if tool.name not in covered:
            yield from schema_questions(tool, titles[tool.name])

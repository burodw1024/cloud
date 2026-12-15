"""Business vocabulary for permitted MCP tools and row-local arithmetic."""
import json
import re
from decimal import Decimal, DecimalException, localcontext

from .models import SemanticDataset


def catalog(names):
    records = SemanticDataset.objects.filter(active=True, tool__name__in=names,
                                             tool__is_active=True).select_related('tool')
    records = records.prefetch_related('semanticparameter_set', 'semanticcolumn_set',
                                       'semanticmetric_set', 'semanticsynonym_set',
                                       'semanticexample_set')
    grouped = {}
    for dataset in records:
        grouped.setdefault(dataset.tool.name, {})[dataset.operation] = dataset
    return {name: entries[''] if set(entries) == {''} else entries
            for name, entries in grouped.items()}


def resolve(entry, arguments):
    if not isinstance(entry, dict):
        return entry
    operation = arguments.get('operation')
    if '' in entry or not isinstance(operation, str) or operation not in entry:
        raise ValueError('Select an active report operation.')
    selected = entry[operation]
    params = arguments.get('params')
    if set(arguments) != {'operation', 'params'} or not isinstance(params, dict):
        raise ValueError('Expected operation and params.')
    keys = {p.key for p in selected.semanticparameter_set.all()}
    if set(params) != keys or any(type(v) not in (str, int, float, bool) for v in params.values()):
        raise ValueError('Unexpected report parameters.')
    return selected


def describe(dataset):
    if isinstance(dataset, dict):
        return 'Choose one operation and pass its inputs inside params ({} if empty). ' + json.dumps(
            {op: json.loads(describe(d)) for op, d in dataset.items()}, ensure_ascii=False)
    def fields(items):
        return {x.key: [x.label, x.label_bn, getattr(x, 'source', None) or getattr(x, 'kind', 'derived')]
                for x in items.all()}

    return json.dumps({
        'dataset': dataset.title, 'domain': dataset.domain, 'row': dataset.grain,
        'inputs': fields(dataset.semanticparameter_set),
        'outputs': fields(dataset.semanticcolumn_set),
        'calculated outputs': fields(dataset.semanticmetric_set),
        'aliases': {s.term: s.target for s in dataset.semanticsynonym_set.all()},
        'examples': [x.question for x in dataset.semanticexample_set.all()],
    }, ensure_ascii=False)


def calculate(metric, row):
    a, b = row.get(metric.left), row.get(metric.right)
    if any(type(v) not in (int, float, Decimal) for v in (a, b)):
        return None
    try:
        with localcontext() as ctx:
            ctx.prec = 48
            a, b = Decimal(str(a)), Decimal(str(b))
            if not a.is_finite() or not b.is_finite():
                return None
            if metric.operation == 'add':
                value = a + b
            elif metric.operation == 'subtract':
                value = a - b
            elif metric.operation in ('divide', 'percent') and b:
                value = a / b * (100 if metric.operation == 'percent' else 1)
            else:
                return None
            return format(value.quantize(Decimal('0.01')), 'f') + (
                '%' if metric.operation == 'percent' else '')
    except DecimalException:
        return None


def present(dataset, query, raw, texts, hr_operation=None):
    data = raw.get('structuredContent')
    if data is None and len(texts) == 1:
        data = json.loads(texts[0], parse_float=Decimal)
    if (not isinstance(data, dict) or data.get('error') or data.get('isError')
            or data.get('success') is False):
        raise ValueError('Expected successful report')
    if data.get('ok') is False or data.get('truncated'):
        raise ValueError('Failed or partial report')
    if dataset.operation and data.get('operation', dataset.operation) != dataset.operation:
        raise ValueError('Operation mismatch')
    if dataset.response_path:
        for part in dataset.response_path.split('.'):
            if not isinstance(data, dict) or part not in data or data.get('truncated'):
                raise ValueError('Incomplete report path')
            data = data[part]
        if isinstance(data, list):
            data = {'rows': data}
        if not isinstance(data, dict) or data.get('truncated') or data.get('error') or data.get('ok') is False:
            raise ValueError('Invalid nested report')
    if hr_operation is not None:
        from .hr_preset import normalize
        data = normalize(data, hr_operation)
    rows = data.get('rows') if 'rows' in data or 'columns' in data else [data]
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError('Expected report rows')
    bn = bool(re.search('[\u0980-\u09ff]', query))
    columns = list(dataset.semanticcolumn_set.all())
    metrics = list(dataset.semanticmetric_set.all())
    numeric = {x.key for x in columns if x.kind in ('amount', 'count')}
    fields = columns + metrics
    keys = {x.key for x in fields}
    if (not columns or len(keys) != len(fields)
            or any({m.left, m.right} - numeric for m in metrics)):
        raise ValueError('Invalid dataset configuration')
    labels = {x.key: (x.label_bn if bn and x.label_bn else x.label) for x in fields}
    if len(set(labels.values())) != len(fields):
        raise ValueError('Duplicate display labels')
    terms = [(s.term, s.target) for s in dataset.semanticsynonym_set.all()]
    terms.extend((term, x.key) for x in fields for term in (x.label, x.label_bn, x.key) if term)
    matches = [(len(t), key) for t, key in terms if key in keys and t.casefold() in query.casefold()]
    focus = max(matches)[1] if matches else None
    output = []
    missing = 'অনুপলব্ধ' if bn else 'Unavailable'
    for row in rows:
        if any(x.key not in row or isinstance(row[x.key], (list, dict)) for x in columns):
            raise ValueError('Output schema changed')
        values = {labels[x.key]: row[x.key] if row[x.key] is not None else missing for x in columns}
        for m in metrics:
            result = None if row.get('invalid_amount_count') else calculate(m, row)
            values[labels[m.key]] = result if result is not None else missing
        output.append(values)
    answer = dataset.title
    if focus and len(output) == 1:
        answer = f'{labels[focus]} — {output[0][labels[focus]]}'
    return answer, {'columns': list(labels.values()), 'rows': output}


def configure_oracle(dataset):
    """Populate an inactive draft from the known NiFi contract, preserving edits."""
    if dataset.tool.name != 'oracle-branch-activity' or dataset.active:
        raise ValueError('Select an inactive Oracle activity dataset.')
    for key, label, bn, kind in [
        ('branch_code', 'Branch', 'শাখা', 'dimension'),
        ('from_date', 'From', 'শুরু', 'date'),
        ('to_date_exclusive', 'Until (exclusive)', 'শেষ (বাদে)', 'date'),
        ('loanpaid_total', 'Loan payment', 'ঋণ আদায়', 'amount'),
        ('intpaid_total', 'Interest payment', 'সুদ আদায়', 'amount'),
        ('deposit_total', 'Total deposit', 'মোট জমা', 'amount'),
        ('withdrawal_total', 'Total withdrawal', 'মোট উত্তোলন', 'amount'),
        ('loan_row_count', 'Loan records', 'ঋণ রেকর্ড', 'count'),
        ('saving_row_count', 'Savings records', 'সঞ্চয় রেকর্ড', 'count'),
        ('invalid_amount_count', 'Invalid amounts', 'অবৈধ পরিমাণ', 'count'),
    ]:
        labels = dict(label=label, label_bn=bn)
        dataset.semanticcolumn_set.get_or_create(key=key, defaults=dict(labels, kind=kind))
        if kind in ('dimension', 'date'):
            dataset.semanticparameter_set.get_or_create(
                key=key, defaults=dict(labels, source='date' if kind == 'date' else 'scope'))
    for key, label, bn, op, left, right in [
        ('net_savings', 'Net savings', 'নিট সঞ্চয়', 'subtract', 'deposit_total', 'withdrawal_total'),
        ('withdrawal_ratio', 'Withdrawal percentage', 'উত্তোলনের হার', 'percent', 'withdrawal_total', 'deposit_total'),
        ('deposit_per_record', 'Deposit per savings record', 'রেকর্ড প্রতি জমা', 'divide', 'deposit_total', 'saving_row_count'),
    ]:
        dataset.semanticmetric_set.get_or_create(key=key, defaults=dict(
            label=label, label_bn=bn, operation=op, left=left, right=right))
    for term, target in [('net deposits', 'net_savings'), ('নিট সঞ্চয়', 'net_savings'),
                         ('জমা', 'deposit_total'), ('withdrawals', 'withdrawal_total')]:
        dataset.semanticsynonym_set.get_or_create(term=term, defaults={'target': target})
    dataset.semanticexample_set.get_or_create(question='What were my branch’s net savings last month?')

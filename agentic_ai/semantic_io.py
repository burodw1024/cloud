"""Version 1 JSON interchange. Changes are confined to inactive semantic records."""
import hashlib
import json

from django.core import signing
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import AgentTool, SemanticDataset

HEADER = ('domain', 'operation', 'response_path', 'title', 'grain')
FIELDS = {
    'parameters': ('semanticparameter_set', ('key', 'label', 'label_bn', 'source')),
    'columns': ('semanticcolumn_set', ('key', 'label', 'label_bn', 'kind')),
    'metrics': ('semanticmetric_set', ('key', 'label', 'label_bn', 'operation', 'left', 'right')),
    'synonyms': ('semanticsynonym_set', ('term', 'target')),
    'examples': ('semanticexample_set', ('question',)),
}


def export_one(dataset):
    doc = {key: getattr(dataset, key) for key in HEADER}
    doc['tool'] = dataset.tool.name
    for key, (manager, attrs) in FIELDS.items():
        rows = getattr(dataset, manager).order_by('pk').values(*attrs)
        doc[key] = [r['question'] for r in rows] if key == 'examples' else list(rows)
    return doc


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('Duplicate JSON property')
    return obj


def parse(raw):
    if len(raw) > 1048576:
        raise ValueError('Maximum upload size is 1 MiB.')
    obj = json.loads(raw, object_pairs_hook=unique)
    if isinstance(obj, dict) and 'datasets' in obj:
        if set(obj) != {'version', 'datasets'} or obj['version'] != 1:
            raise ValueError('Expected version 1 and datasets.')
        obj = obj['datasets']
    docs = [obj] if isinstance(obj, dict) else obj
    if not isinstance(docs, list) or not 1 <= len(docs) <= 100:
        raise ValueError('Expected 1 to 100 datasets.')
    return docs


def save_one(doc, seen):
    if not isinstance(doc, dict) or set(doc) - set(HEADER) - set(FIELDS) - {'tool'}:
        raise ValueError('Unexpected dataset fields. Activation and permissions cannot be imported.')
    if any(not isinstance(doc.get(k, ''), str) for k in (*HEADER, 'tool')):
        raise ValueError('Dataset properties must be strings.')
    name, op = doc.get('tool'), doc.get('operation', '')
    if (name, op) in seen:
        raise ValueError('Duplicate tool and operation.')
    seen.add((name, op))
    tool = AgentTool.objects.select_for_update().filter(name=name).first()
    if not tool:
        raise ValueError(f'Unknown registered tool {name}')
    dataset = SemanticDataset.objects.select_for_update().filter(tool=tool, operation=op).first()
    if dataset and dataset.active:
        raise ValueError(f'Deactivate {name}/{op} before replacing it.')
    before = export_one(dataset) if dataset else None
    dataset = dataset or SemanticDataset(tool=tool)
    for key in HEADER:
        setattr(dataset, key, doc.get(key, ''))
    dataset.full_clean()
    dataset.save()
    if not doc.get('columns'):
        raise ValueError('Include at least one output column.')
    targets = set()
    for section, (attr, keys) in FIELDS.items():
        rows = doc.get(section, [])
        if not isinstance(rows, list) or len(rows) > 250:
            raise ValueError(f'Expected a list of up to 250 {section}.')
        manager = getattr(dataset, attr)
        manager.all().delete()
        used = set()
        for row in rows:
            if section == 'examples' and isinstance(row, str):
                row = {'question': row}
            if (not isinstance(row, dict) or set(row) - set(keys)
                    or any(not isinstance(v, str) for v in row.values())):
                raise ValueError(f'Invalid {section} entry.')
            entry = manager.model(dataset=dataset, **row)
            entry.full_clean()
            key = getattr(entry, keys[0])
            if key in used:
                raise ValueError(f'Duplicate {section} entry.')
            used.add(key)
            if section in ('columns', 'metrics'):
                targets.add(key)
            if section == 'synonyms' and entry.target not in targets:
                raise ValueError(f'Unknown synonym target {entry.target}')
            entry.save()
    after = export_one(dataset)
    return before, after


@transaction.atomic
def process(raw, user_id, confirmation=None):
    docs = parse(raw)
    changes, seen = [], set()
    for index, doc in enumerate(docs, 1):
        try:
            changes.append(save_one(doc, seen))
        except (ValidationError, ValueError) as exc:
            raise ValueError(f'Dataset {index} — {exc}') from exc
    digest = hashlib.sha256(json.dumps([str(user_id), changes], sort_keys=True).encode()).hexdigest()
    if confirmation is None:
        transaction.set_rollback(True)
        return changes, signing.dumps(digest, salt='semantic-preview')
    if signing.loads(confirmation, salt='semantic-preview', max_age=900) != digest:
        raise ValueError('Draft or file changed. Preview again.')
    return changes, None

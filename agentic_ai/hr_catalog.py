"""Deployment-owned HR report definitions. Never accept identifiers from chat."""
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

PATTERNS = {
    'code': r'[A-Za-z0-9][A-Za-z0-9_-]{0,39}',
    'name': r"[^\W\d_][^\W\d_'-]*(?:['-][^\W\d_]+)*",
    'label': r"[\w\u0980-\u09ff][\w\u0980-\u09ff'-]{0,59}",
}
IDENT = r'[A-Z][A-Z0-9_]{0,29}'
RESERVED = {'employee_total', 'employee_gender_summary', 'employee_status_summary'}
SLOT = re.compile(r'{([a-z][a-z0-9_]*)}')


def normalize(text):
    return ' '.join(unicodedata.normalize('NFC', text).split()).rstrip('?.!।')


@dataclass(frozen=True)
class CatalogReport:
    title: str
    questions: tuple
    columns: dict
    inputs: dict
    view: str
    sensitive: bool
    dated: bool = False

    @property
    def labels(self):
        return tuple(k for k, v in self.columns.items() if v == 'dimension')

    def validate(self, params):
        if not isinstance(params, dict) or params.keys() != self.inputs.keys():
            raise ValueError('Unexpected HR parameters')
        for key, value in params.items():
            kind = self.inputs[key][1]
            if (not isinstance(value, str) or len(value) > 80
                    or not all(re.fullmatch(PATTERNS[kind], word) for word in value.split(' '))
                    or kind == 'code' and ' ' in value
                    or kind == 'name' and len(value) < 2):
                raise ValueError('Invalid HR input')

    def statement(self):
        terms = []
        for key, (column, kind) in self.inputs.items():
            if kind == 'name':
                terms.append(f"INSTR(UPPER({column}), UPPER(:{key})) > 0")
            elif kind == 'label':
                terms.append(f"UPPER({column}) = UPPER(:{key})")
            else:
                terms.append(f"{column} = :{key}")
        where = ' WHERE ' + ' AND '.join(terms) if terms else ''
        columns = ', '.join(self.columns)
        if self.columns == {'TOTAL_EMPLOYEES': 'count'} and self.inputs:
            columns = 'COUNT(DISTINCT EMPLOYEEID) AS TOTAL_EMPLOYEES'
        elif self.columns in ({'EVENT_COUNT': 'count'}, {'EDUCATION_COUNT': 'count'}) and self.inputs:
            columns = 'COUNT(*) AS ' + next(iter(self.columns))
        return f'SELECT {columns} FROM {self.view}{where}'

    def result(self, rows):
        if not self.labels and len(rows) != 1:
            raise ValueError('Expected a single summary')
        for row in rows:
            if not isinstance(row, dict) or row.keys() != self.columns.keys():
                raise ValueError('Unexpected HR fields')
            for k, kind in self.columns.items():
                value = row[k]
                if kind == 'count':
                    if type(value) is not int or not 0 <= value < 2**53:
                        raise ValueError('Invalid count')
                elif (not isinstance(value, str) or not value.strip() or len(value) > 200
                      or not value.isprintable() or value.lstrip()[0] in '=+-@'):
                    raise ValueError('Invalid dimension')
        return self.title, {'columns': list(self.columns), 'rows': rows}


def load_catalog(path, existing):
    if not path:
        return {}
    records = json.loads(Path(path).read_text(encoding='utf-8'))
    reports = {}
    for op, item in records.items():
        spec = CatalogReport(**item)
        if (op in existing or op in RESERVED or not re.fullmatch('[a-z][a-z0-9_]{1,79}', op)
                or not re.fullmatch('HR_RPT_[A-Z0-9_]{1,23}', spec.view)
                or not spec.columns or spec.dated or type(spec.sensitive) is not bool
                or not spec.questions or not isinstance(spec.questions, list)
                or not isinstance(spec.inputs, dict) or not isinstance(spec.columns, dict)
                or not spec.title.strip() or len(spec.title) > 120):
            raise ValueError('Invalid HR report definition')
        for col, kind in spec.columns.items():
            if not re.fullmatch(IDENT, col) or kind not in ('dimension', 'count'):
                raise ValueError('Invalid output column')
        for key, (col, kind) in spec.inputs.items():
            if (not re.fullmatch('[a-z][a-z0-9_]{0,27}', key)
                    or not re.fullmatch(IDENT, col) or kind not in PATTERNS):
                raise ValueError('Invalid bind definition')
        for q in spec.questions:
            if (sorted(SLOT.findall(q)) != sorted(spec.inputs)
                    or re.search('[{}]', SLOT.sub('', q)) or not q.strip() or len(q) > 300):
                raise ValueError('Every template must cover every input exactly once')
        reports[op] = spec
    return reports


def _capture(key, spec):
    kind = spec.inputs[key][1]
    word = PATTERNS[kind]
    # Require quotes around phrases so a trailing condition cannot be swallowed.
    pattern = word if kind == 'code' else f'(?:{word}|"{word}(?: {word}){{1,7}}")'
    return f'(?P<{key}>{pattern})'


def match(question, reports):
    text = normalize(question)
    if not text or len(text) > 400:
        return None
    matches = []
    for op, spec in reports.items():
        for template in spec.questions:
            parts = SLOT.split(normalize(template))
            pattern = ''.join(re.escape(part) if i % 2 == 0 else
                              _capture(part, spec)
                              for i, part in enumerate(parts))
            found = re.fullmatch(pattern, text, flags=re.IGNORECASE)
            if found:
                params = {k: v.strip('"') for k, v in found.groupdict().items()}
                spec.validate(params)
                if (op, params) not in matches:
                    matches.append((op, params))
    if len(matches) > 1:
        raise ValueError('Ambiguous HR question')
    if matches:
        op, params = matches[0]
        return {'report': op, 'filters': params}

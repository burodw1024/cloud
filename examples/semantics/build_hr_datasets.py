"""Emit semantic import JSON. No database connection or access changes."""
import json
from pathlib import Path
import sys


def build(path):
    datasets = []
    for op, spec in json.loads(Path(path).read_text(encoding='utf-8')).items():
        datasets.append({
            'tool': 'oracle-hr-analytics', 'domain': 'HR', 'operation': op,
            'title': spec['title'], 'grain': 'One row per ' + spec['title'],
            'response_path': 'data.result.rows',
            'parameters': [{'key': k, 'source': 'filter', 'label': k.replace('_', ' ').title()}
                           for k in spec['inputs']],
            'columns': [{'key': k, 'kind': v, 'label': k.replace('_', ' ').title()}
                        for k, v in spec['columns'].items()],
            'examples': spec['questions'],
        })
    return {'version': 1, 'datasets': datasets}


if __name__ == '__main__':
    print(json.dumps(build(sys.argv[1]), ensure_ascii=False, indent=2))

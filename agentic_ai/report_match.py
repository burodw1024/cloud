"""Match whole reporting requests against the current catalog, never by substring."""
import re
import unicodedata


def question_key(value):
    text = ' '.join(unicodedata.normalize('NFC', value).casefold().split()).rstrip('?.।! ')
    text = re.sub(r'^(?:please )?(?:show (?:me )?|give me |list )?(?:the )?', '', text)
    text = re.sub(r'^(?:অনুগ্রহ করে |দয়া করে )', '', text)
    # Remove presentation wording only. Retain identifiers, negations, dates and ranking.
    return re.sub(r' (?:দেখাও|দেখান|বলুন|বলো|কত)(?: প্লিজ)?$', '', text).strip()


def catalog_selection(config, query, tools, validator):
    """Choose a unique parameterless read report. Dispatch remains in the gateway."""
    key = question_key(query)
    if not key:
        return None
    matches = []
    for tool in tools:
        entry = config.get('_datasets', {}).get(tool.name)
        if not entry:
            continue
        for operation, dataset in (entry.items() if isinstance(entry, dict) else [('', entry)]):
            examples = getattr(dataset, 'semanticexample_set', None)
            if examples is None:
                continue
            labels = [getattr(dataset, 'title', '')] + [e.question for e in examples.all()]
            if any(isinstance(label, str) and question_key(label) == key for label in labels):
                matches.append((tool, operation, dataset))
    if len(matches) != 1:
        return None
    tool, operation, dataset = matches[0]
    hints = getattr(tool, 'annotations', None)
    if (tool.name in config.get('_policies', {}) or not hints or hints.readOnlyHint is not True
            or hints.destructiveHint is True or dataset.semanticparameter_set.all()):
        return None
    args = {'operation': operation, 'params': {}} if operation else {}
    if not validator(tool.inputSchema).is_valid(args):
        return None
    return tool.name, args

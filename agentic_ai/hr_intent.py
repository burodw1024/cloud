"""Independent, whole-question checks for the aggregate HR pilot."""
import re
import unicodedata

_TOTAL = {
    'how many employees across all statuses', 'how many employees do we have',
    'how many employees are there', 'how many employees', 'total employees',
    'total employee count', 'what is the total number of employees',
    'what is the total employee count', 'headcount', 'total headcount',
    'মোট কর্মী কতজন', 'মোট জনবল কত', 'মোট কর্মী সংখ্যা কত',
}
_GROUPS = {
    'gender': 'gender', 'genders': 'gender',
    'employment status': 'employment_status', 'employment statuses': 'employment_status',
    'লিঙ্গভিত্তিক কর্মী সংখ্যা কত': 'gender',
    'লিঙ্গ অনুযায়ী কর্মী সংখ্যা কত': 'gender',
    'চাকরির অবস্থা অনুযায়ী কর্মী সংখ্যা কত': 'employment_status',
}
_GROUPS = {unicodedata.normalize('NFC', key): value for key, value in _GROUPS.items()}


def requested_plan(question):
    """Refuse unaccounted words. A plan schema alone cannot detect omitted filters."""
    from .hr_catalog import match
    from .hr_reports import CATALOG
    custom = match(question, CATALOG)
    if custom:
        return custom
    text = ' '.join(unicodedata.normalize('NFC', question).casefold().split()).rstrip('?.।!').strip()
    text = re.sub(r'^(?:please )?(?:show (?:me )?|give me |list )?(?:the )?', '', text)
    if CATALOG:
        text = _catalog_alias(text)
    # Normalize only unambiguous workforce nouns. Other words (including
    # negations, dates and qualifiers) must be consumed by the full grammar.
    text = re.sub(r'\b(?:staff members|staff|workers|personnel)\b', 'employees', text)
    text = re.sub(r'\bemployees counts?\b', 'employee count', text)
    from .hr_reports import extended_plan
    extra = extended_plan(text)
    if extra:
        return extra
    plan = {'metric': 'employee_count'}
    if text in {'how many active employees', 'how many active employees are there',
                'how many active employees do we have', 'active employee count',
                'total active employees', 'সক্রিয় কর্মী কতজন', 'মোট সক্রিয় কর্মী কতজন'}:
        return dict(plan, dimension='employment_status', category='regular')
    # Whole-question grammar for category-filtered counts; the same governed
    # plan validation checks every word and rejects unrepresented extra filters.
    gender = re.fullmatch(
        r'(?:(?:how many|count(?: of)?|(?:what is )?(?:the )?(?:total )?number of) '
        r'(?P<prefix>female|male|women|men) employees(?: are there| do we have)?'
        r'|(?:total )?(?P<suffix>female|male|women|men) employee counts?)', text)
    if gender:
        category = gender['prefix'] or gender['suffix']
        return dict(plan, dimension='gender',
                    category={'women': 'female', 'men': 'male'}.get(category, category))
    # Compose the count intent from grammatical slots, not a list of
    # complete utterances. Both question-word orders are common in Bangla.
    # Every token must be consumed; never discard a date, branch or status.
    bn_gender = r'(?P<category>নারী|মহিলা|পুরুষ)'
    bn_worker = r'(?:কর্মী|কর্মচারী|স্টাফ)(?:র|দের)?'
    bn_total = r'(?:(?:মোট|সর্বমোট) )?'
    bn_how_many = r'কত(?:জন| জন)?'
    bn_count = r'(?:সংখ্যা(?: ' + bn_how_many + r')?|' + bn_how_many + r')'
    bn_ending = r'(?: আছে| আছেন| রয়েছে| রয়েছেন| রয়েছেন)?'
    for grammar in (
        bn_total + bn_gender + ' ' + bn_worker + ' ' + bn_count + bn_ending,
        bn_total + bn_how_many + ' ' + bn_gender + ' ' + bn_worker
        + r'(?: সংখ্যা)?' + bn_ending,
        r'(?:মোট|সর্বমোট) ' + bn_gender + ' ' + bn_worker,
    ):
        gender_bn = re.fullmatch(grammar, text)
        if gender_bn:
            return dict(plan, dimension='gender',
                        category='male' if gender_bn['category'] == 'পুরুষ' else 'female')
    if text in _TOTAL or re.fullmatch(r'(?:what is (?:the )?)?(?:total )?number of employees', text):
        return dict(plan, dimension='overall')
    if text in _GROUPS and text.endswith('কত'):
        return dict(plan, dimension=_GROUPS[text])
    rank = re.fullmatch(r'(top|bottom) ([1-9][0-9]{0,2}) (genders?|employment status(?:es)?) by employee count', text)
    if rank:
        return dict(plan, dimension=_GROUPS[rank[3]], limit=int(rank[2]),
                    order='desc' if rank[1] == 'top' else 'asc')
    grouped = re.fullmatch(
        r'(?:count employees|employee counts?|employees|headcount) by (gender|employment status)'
        r'(?: (?:in )?(ascending|descending)(?: order)?| for ([\w-]{1,80}))?', text)
    if not grouped:
        raise ValueError('Unsupported HR question')
    if grouped[2]:
        plan['order'] = 'asc' if grouped[2] == 'ascending' else 'desc'
    if grouped[3]:
        plan['category'] = grouped[3]
    return dict(plan, dimension=_GROUPS[grouped[1]])


def _catalog_alias(text):
    """Only equivalent full utterances may use an existing aggregate plan."""
    aliases = {
        'how many employees are there in the organization': 'total employee count',
        'how many employees are there in each employment status': 'employee count by employment status',
        'how many employees are there in each designation': 'employee count by designation',
        'how many employees work in each branch': 'employee count by branch',
        'how many employees have regular employment status': 'employee count by employment status for regular',
        'how many employees are there in each department': 'employee count by department',
        'employee count by educational qualification': 'count employees by qualification',
        'how many regular female employees work in each branch': 'regular female employees by branch',
        'number of employees who joined each month': 'monthly joining trends',
    }
    ranking = re.fullmatch(r'which ([1-9][0-9]{0,2}) branches have the highest number of employees', text)
    if ranking:
        return f'top {ranking[1]} branches by employee count'
    ranking = re.fullmatch(r'what are the top ([1-9][0-9]{0,2}) designations by employee count', text)
    if ranking:
        return f'top {ranking[1]} designations by employee count'
    return aliases.get(text, text)

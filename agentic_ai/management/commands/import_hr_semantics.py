from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from agentic_ai.hr_preset import AgentTool, TOOL, load_hr


class Command(BaseCommand):
    help = 'Create or complete the inactive HR counts draft. Defaults to dry run.'

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument('--apply', action='store_true')
        mode.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **options):
        with transaction.atomic():
            try:
                draft = load_hr(AgentTool.objects.get(name=TOOL).pk)
            except AgentTool.DoesNotExist:
                raise CommandError('Register oracle_hr_analytics first.')
            except ValueError as exc:
                raise CommandError(str(exc)) from exc
            if not options['apply']:
                transaction.set_rollback(True)
                return 'Dry run successful. No draft saved.'
        return f'Inactive HR draft ready for review (ID {draft.pk}).'

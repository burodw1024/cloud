from django.contrib import admin
from .models import (AgentTool, AgentRunLog, AgentApprovalRequest, BusinessModule,
                     LoanZone, LoanBranch, LoanAccessPolicy, LoanAccessEvent)


class ReadOnlyAccessAdmin(admin.ModelAdmin):
    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in self.model._meta.fields] + [field.name for field in self.model._meta.many_to_many]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LoanZone)
class LoanZoneAdmin(ReadOnlyAccessAdmin):
    list_display = ('code', 'name', 'is_active')
    search_fields = ('code', 'name')


@admin.register(LoanBranch)
class LoanBranchAdmin(ReadOnlyAccessAdmin):
    list_display = ('code', 'name', 'zone', 'is_active')
    search_fields = ('code', 'name')
    list_filter = ('zone', 'is_active')
    list_select_related = ('zone',)


@admin.register(LoanAccessPolicy)
class LoanAccessPolicyAdmin(ReadOnlyAccessAdmin):
    list_display = ('user', 'mode', 'expires_at', 'updated_by', 'updated_at')
    list_filter = ('mode',)
    search_fields = ('user__username',)
    list_select_related = ('user', 'updated_by')


@admin.register(LoanAccessEvent)
class LoanAccessEventAdmin(ReadOnlyAccessAdmin):
    list_display = ('created_at', 'actor_label', 'subject_label', 'action', 'reason')
    list_filter = ('action',)
    search_fields = ('actor_label', 'subject_label', 'reason')
    list_select_related = ('actor', 'subject')
    date_hierarchy = 'created_at'


@admin.register(BusinessModule)
class BusinessModuleAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'is_active', 'sort_order')
    list_filter = ('is_active',)
    search_fields = ('name', 'description')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(AgentTool)
class AgentToolAdmin(admin.ModelAdmin):
    actions = ['load_hr_counts']

    def get_readonly_fields(self, request, obj=None):
        return () if request.user.is_superuser else ('semantic_policy',)

    def has_hr_import_permission(self, request):
        return request.user.is_superuser

    @admin.action(description='Load HR employee counts draft', permissions=['hr_import'])
    def load_hr_counts(self, request, queryset):
        from .hr_preset import load_hr
        if not request.user.is_superuser or queryset.count() != 1:
            self.message_user(request, 'Select only oracle-hr-analytics.', level='error')
            return
        try:
            load_hr(queryset.get().pk)
        except ValueError as exc:
            self.message_user(request, str(exc), level='error')
            return
        self.message_user(request, 'Review the inactive HR draft under Semantic datasets.')


    list_display = ("name", "display_name", "module", "category", "is_active", "requires_approval", "created_at")
    search_fields = ("name", "display_name", "description", "category")
    list_filter = ("module", "category", "is_active", "requires_approval", "requires_loan_scope", "loan_access_mode")


@admin.register(AgentRunLog)
class AgentRunLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "detected_intent", "selected_tool", "status", "risk_level")
    search_fields = ("user__username", "user_query", "final_answer", "error_message", "selected_tool", "detected_intent")
    list_filter = ("status", "risk_level", "selected_tool")
    readonly_fields = tuple(field.name for field in AgentRunLog._meta.fields)
    list_select_related = ("user",)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AgentApprovalRequest)
class AgentApprovalRequestAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "tool_name", "action_type", "status", "approved_by")
    search_fields = ("tool_name", "action_type")
    list_filter = ("status", "tool_name")
    readonly_fields = ("created_at", "updated_at")


from .models import (SemanticDataset, SemanticColumn, SemanticParameter,
                     SemanticMetric, SemanticSynonym, SemanticExample)


class ParameterInline(admin.TabularInline):
    model = SemanticParameter
    extra = 0


class ColumnInline(admin.TabularInline):
    model = SemanticColumn
    extra = 0


class MetricInline(admin.TabularInline):
    model = SemanticMetric
    extra = 0


class SynonymInline(admin.TabularInline):
    model = SemanticSynonym
    extra = 0


class ExampleInline(admin.TabularInline):
    model = SemanticExample
    extra = 0


from .semantic_admin import TransferMixin


@admin.register(SemanticDataset)
class SemanticDatasetAdmin(TransferMixin, admin.ModelAdmin):
    list_display = ('title', 'tool', 'domain', 'operation', 'grain', 'active')
    list_filter = ('active',)
    inlines = [ParameterInline, ColumnInline, MetricInline, SynonymInline, ExampleInline]
    actions = ['oracle_preset', 'discover', 'export_json']
    change_list_template = 'admin/agentic_ai/semanticdataset/change_list.html'
    search_fields = ('title', 'tool__name')
    list_select_related = ('tool',)

    def get_readonly_fields(self, request, obj=None):
        return ('tool',) if obj else ()

    def has_configure_permission(self, request):
        return request.user.is_superuser

    @admin.action(description='Load Oracle branch activity defaults', permissions=['configure'])
    def oracle_preset(self, request, queryset):
        from django.db import transaction
        from .semantic import configure_oracle
        with transaction.atomic():
            drafts = queryset.filter(active=False, tool__name='oracle-branch-activity', operation='')
            for draft in drafts:
                configure_oracle(draft)
            self.message_user(request, f'Configured {len(drafts)} inactive Oracle datasets.')

    @admin.action(description='Discover MCP fields for inactive datasets', permissions=['configure'])
    def discover(self, request, queryset):
        from asgiref.sync import async_to_sync
        from django.core.exceptions import ValidationError
        from django.core.validators import validate_slug
        from django.db import transaction
        from .mcp_gateway import discover_gateway, load_gateway_config
        from .application_scope import SCOPE_FIELD
        from .loan_access import strip_server_authorization
        drafts = list(queryset.filter(active=False).select_related('tool'))
        if not drafts:
            self.message_user(request, 'Select inactive datasets.', level='warning')
            return
        try:
            tools = async_to_sync(discover_gateway)(load_gateway_config())
        except Exception:
            self.message_user(request, 'MCP discovery failed. Check gateway connectivity.', level='error')
            return
        count = 0
        with transaction.atomic():
            names = {d.tool.name for d in drafts}
            discovered = {t.name: t for t in strip_server_authorization([t for t in tools if t.name in names])}
            for dataset in drafts:
                tool = discovered.get(dataset.tool.name)
                if tool is None:
                    continue
                inputs = tool.inputSchema or {}
                outputs = getattr(tool, 'outputSchema', None) or {}
                if dataset.operation:
                    inputs = inputs.get('properties', {}).get('params', {})
                if dataset.response_path:
                    for part in dataset.response_path.split('.'):
                        outputs = outputs.get('properties', {}).get(part, {})
                if outputs.get('type') == 'array':
                    outputs = outputs.get('items', {})
                for schema, manager, defaults in [
                    (inputs, dataset.semanticparameter_set, {'source': 'filter'}),
                    (outputs, dataset.semanticcolumn_set, {'kind': 'dimension'}),
                ]:
                    for key, spec in (schema or {}).get('properties', {}).items():
                        if key == SCOPE_FIELD or len(key) > 100 or not isinstance(spec, dict):
                            continue
                        try:
                            validate_slug(key)
                        except ValidationError:
                            continue
                        if spec.get('type') in ('array', 'object'):
                            continue
                        _, created = manager.get_or_create(
                            key=key, defaults=dict(defaults, label=key.replace('_', ' ').capitalize(),
                                               **({'kind': 'count' if spec.get('type') == 'integer' else 'amount'}
                                                  if 'kind' in defaults and spec.get('type') in ('integer', 'number') else {})))
                        count += int(created)
        self.message_user(request, f'Added {count} fields. Review types and enter missing columns manually.')

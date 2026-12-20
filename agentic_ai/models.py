import re
import uuid

from django.db import models
from django.db.models import Exists, OuterRef, Q
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from django.core.validators import RegexValidator


scope_code = RegexValidator(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$', 'Use an exact code of up to 32 letters, digits, dots, underscores or hyphens.')


class LoanDivision(models.Model):
    code = models.CharField(max_length=32, primary_key=True, validators=[scope_code])
    name = models.CharField(max_length=150)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['code']

    def __str__(self):
        return f'{self.code} · {self.name}'


class LoanZone(models.Model):
    division_code = models.CharField(max_length=32, blank=True, validators=[scope_code])
    division_name = models.CharField(max_length=150, blank=True)
    code = models.CharField(max_length=32, unique=True, validators=[scope_code])
    name = models.CharField(max_length=150)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['code']

    def __str__(self):
        return f'{self.code} · {self.name}'


class LoanArea(models.Model):
    code = models.CharField(max_length=32, primary_key=True, validators=[scope_code])
    name = models.CharField(max_length=150)
    zone = models.ForeignKey(LoanZone, on_delete=models.PROTECT, related_name='areas')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['code']

    def __str__(self):
        return f'{self.code} · {self.name}'


class LoanBranchQuerySet(models.QuerySet):
    def active_hierarchy(self, *, require_complete=True):
        divisions = LoanDivision.objects.filter(code=OuterRef('zone__division_code'), is_active=True)
        areas = LoanArea.objects.filter(code=OuterRef('area_code'), zone_id=OuterRef('zone_id'), is_active=True)
        branches = self.filter(is_active=True, zone__is_active=True)
        if require_complete:
            return branches.filter(Exists(divisions), Exists(areas))
        # Explicit policies can still cover legacy directory records with blank parent codes.
        return branches.filter(Q(zone__division_code='') | Exists(divisions),
                               Q(area_code='') | Exists(areas))


class LoanBranch(models.Model):
    objects = LoanBranchQuerySet.as_manager()

    area_code = models.CharField(max_length=32, blank=True, validators=[scope_code])
    area_name = models.CharField(max_length=150, blank=True)
    code = models.CharField(max_length=32, unique=True, validators=[scope_code])
    name = models.CharField(max_length=150)
    zone = models.ForeignKey(LoanZone, on_delete=models.PROTECT, related_name='branches')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['code']

    def __str__(self):
        return f'{self.code} · {self.name}'


class LoanAccessPolicy(models.Model):
    MODES = [('NONE', 'No loan data access'), ('SELECTED', 'Selected branches and/or zones'),
             ('ALL', 'All active branches and zones')]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='loan_access_policy')
    mode = models.CharField(max_length=10, choices=MODES, default='NONE')
    branches = models.ManyToManyField(LoanBranch, blank=True)
    zones = models.ManyToManyField(LoanZone, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    updated_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        permissions = [('manage_loan_access', 'Manage user loan data access'),
                       ('grant_all_loan_access', 'Grant all-branch loan data access'),
                       ('manage_loan_directory', 'Manage loan branch and zone directory')]

    def __str__(self):
        return f'{self.user} · {self.get_mode_display()}'


class LoanAccessEvent(models.Model):
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name='+')
    subject = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    actor_label = models.CharField(max_length=150)
    subject_label = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=40)
    reason = models.CharField(max_length=500)
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']


class BusinessModule(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True, allow_unicode=True)
    description = models.TextField(blank=True, max_length=1500)
    starter_questions = models.TextField(blank=True, max_length=10000)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', 'name', 'pk']

    def __str__(self):
        return self.name


class AgentTool(models.Model):
    semantic_policy = models.JSONField(null=True, blank=True, help_text=(
        "Optional HR v2 policy. Restricts this tool to approved aggregate reports. "
        "Leave blank for legacy operation routing."))
    module = models.ForeignKey(BusinessModule, null=True, blank=True,
                               on_delete=models.SET_NULL, related_name='tools')
    name = models.CharField(max_length=150, unique=True)
    description = models.TextField(blank=True)
    display_name = models.CharField(max_length=150, blank=True)
    category = models.CharField(max_length=80, default="General")
    example_question = models.TextField(blank=True, max_length=2000)
    is_active = models.BooleanField(default=True)
    requires_approval = models.BooleanField(default=False)
    requires_loan_scope = models.BooleanField(default=False)
    loan_access_mode = models.CharField(max_length=10, default="SIGNED",
        choices=[("UI", "User Access permissions"), ("APP", "Application-managed branch scope"), ("SIGNED", "Legacy signed access"), ("FIXED", "Legacy fixed NiFi scope")])
    fixed_branch_codes = models.JSONField(default=list, blank=True,
        help_text="Exact full branch allowlist enforced by this tool's NiFi endpoint.")

    allowed_roles = models.JSONField(default=list, blank=True)

    def clean(self):
        super().clean()
        if self.name != self.name.strip() or not self.name.strip():
            raise ValidationError({"name": "Use the exact nonempty gateway tool name without surrounding whitespace."})
        from .semantic_engine import validate_policy
        try:
            validate_policy(self.name, self.semantic_policy)
            if (self.pk and self.is_active and self.semantic_policy is None
                    and AgentTool.objects.filter(pk=self.pk, semantic_policy__isnull=False).exists()):
                raise ValidationError('Disable this tool before clearing its HR policy.')
        except ValueError as exc:
            raise ValidationError({'semantic_policy': str(exc)}) from exc
        codes = self.fixed_branch_codes
        if (not isinstance(codes, list) or len(codes) > 1000
                or any(not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,31}', code) for code in codes)
                or len(set(codes)) != len(codes)):
            raise ValidationError({'fixed_branch_codes': 'Use up to 1000 distinct exact branch codes as strings.'})
        if self.loan_access_mode == 'FIXED' and not codes:
            raise ValidationError({'fixed_branch_codes': 'Enter the full branch scope enforced by the NiFi endpoint.'})
        if self.loan_access_mode == 'APP':
            if codes:
                raise ValidationError({'fixed_branch_codes': 'Clear fixed branches for application-managed scope.'})
            self.requires_loan_scope = True
        if self.loan_access_mode == 'UI' and codes:
            raise ValidationError({'fixed_branch_codes': 'User Access manages the branch scope. Clear the legacy fixed list.'})
        roles = self.allowed_roles
        if not isinstance(roles, list) or any(not isinstance(role, str) or not role.strip() or role != role.strip() for role in roles):
            raise ValidationError({"allowed_roles": 'Use a JSON list of exact group names, for example ["manager", "cashflow"].'})

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class AgentRunLog(models.Model):
    STATUS_CHOICES = [
        ("success", "Success"),
        ("failed", "Failed"),
        ("blocked", "Blocked"),
        ("approval_required", "Approval Required"),
    ]

    RISK_CHOICES = [
        ("low", "Low"),
        ("medium", "Medium"),
        ("high", "High"),
    ]

    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    user_query = models.TextField()
    detected_intent = models.CharField(max_length=150, blank=True, null=True)
    selected_tool = models.CharField(max_length=150, blank=True, null=True)
    tool_input = models.JSONField(default=dict, blank=True)
    tool_output_summary = models.TextField(blank=True, null=True)
    usage_summary = models.JSONField(default=dict, blank=True)
    performance_summary = models.JSONField(default=dict, blank=True)
    final_answer = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=50, choices=STATUS_CHOICES, default="success")
    risk_level = models.CharField(max_length=50, choices=RISK_CHOICES, default="low")
    error_message = models.TextField(blank=True, null=True)
    session_id = models.CharField(max_length=200, blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.selected_tool or 'no-tool'} - {self.status}"


class AgentApprovalRequest(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="agentic_requests",
    )
    action_type = models.CharField(max_length=150)
    tool_name = models.CharField(max_length=150)
    request_payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=50, choices=STATUS_CHOICES, default="pending")

    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_agentic_requests",
    )

    response_note = models.TextField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.tool_name} - {self.status}"


class LoanDirectoryConnection(models.Model):
    """Singleton integration configuration; token ciphertext is never rendered."""
    url = models.URLField(max_length=2048)
    allow_http = models.BooleanField(default=False)
    encrypted_token = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)


class UserToolAccess(models.Model):
    """An explicit selection replaces group-derived tool access for this user."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='tool_access_policy')
    tools = models.ManyToManyField(AgentTool, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class ReportingConnection(models.Model):
    configuration = models.JSONField(default=dict)
    encrypted_credentials = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class DashboardExport(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    title = models.CharField(max_length=150)
    specification = models.JSONField(default=dict)
    source = models.JSONField(default=dict)
    status = models.CharField(max_length=20, default='pending', choices=[
        ('pending', 'Pending'), ('creating', 'Creating'), ('ready', 'Ready'),
        ('failed', 'Needs review'), ('deleted', 'Deleted')])
    table_name = models.CharField(max_length=63, blank=True)
    dataset_id = models.PositiveIntegerField(null=True)
    dashboard_id = models.PositiveIntegerField(null=True)
    chart_ids = models.JSONField(default=list)
    error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        permissions = [('publish_dashboard', 'Export authorized report snapshots to private Superset dashboards')]


class ReportRun(models.Model):
    """Personal history metadata. Report rows remain in the short-lived cache."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    powerbi_report_url = models.URLField(max_length=1000, blank=True)
    snapshot_token = models.CharField(max_length=128, unique=True)
    question = models.TextField()
    source = models.JSONField(default=dict)
    context = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', '-created_at'], name='agentic_run_user_created')]
        permissions = [
            ('export_powerbi_snapshot', 'Export authorized Power BI report snapshots'),
            ('publish_powerbi_report', 'Publish Power BI Report Server reports'),
            ('share_report_whatsapp', 'Share reports through WhatsApp'),
            ('share_report_gmail', 'Share reports through Gmail'),
            ('share_report_outlook', 'Share reports through Outlook'),
            ('share_report_viber', 'Share reports through Viber'),
            ('share_report_sms', 'Share reports through Twilio SMS'),
        ]


class ScheduledReport(models.Model):
    STATUS = [(key, label) for key, label in (
        ('pending', 'Scheduled'), ('running', 'Running'), ('ready', 'Completed'),
        ('failed', 'Needs review'), ('cancelled', 'Cancelled'),
    )]
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    question = models.TextField()
    run_at = models.DateTimeField(db_index=True)
    destination = models.CharField(max_length=20)
    recipient = models.CharField(max_length=254, blank=True)
    status = models.CharField(max_length=12, choices=STATUS, default='pending', db_index=True)
    started_at = models.DateTimeField(null=True, blank=True)
    lease_expires_at = models.DateTimeField(null=True, blank=True)
    delivery_started_at = models.DateTimeField(null=True, blank=True)
    outcome_uncertain = models.BooleanField(default=False)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    report_run = models.ForeignKey(ReportRun, null=True, blank=True, on_delete=models.SET_NULL)
    message = models.CharField(max_length=400, blank=True)

    class Meta:
        ordering = ['-run_at']
        permissions = [('schedule_report', 'Schedule authorized report requests')]


class SemanticDataset(models.Model):
    tool = models.ForeignKey(AgentTool, on_delete=models.CASCADE)
    domain = models.CharField(max_length=80, blank=True, default='')
    operation = models.SlugField(max_length=100, blank=True, default='')
    response_path = models.CharField(max_length=200, blank=True, default='')

    class Meta:
        unique_together = [('tool', 'operation')]

    def clean(self):
        super().clean()
        if self.response_path and not re.fullmatch(r'[A-Za-z0-9_-]+(?:[.][A-Za-z0-9_-]+)*', self.response_path):
            raise ValidationError({'response_path': 'Use dotted object keys such as data.result.rows.'})
        if self.active and self.tool_id:
            others = SemanticDataset.objects.filter(tool_id=self.tool_id, active=True).exclude(pk=self.pk)
            if self.operation:
                others = others.filter(operation='')
            if others.exists():
                raise ValidationError('Use either the default dataset or specific operations for this tool.')
    title = models.CharField(max_length=120)
    grain = models.CharField(max_length=180, help_text="What one result row represents")
    active = models.BooleanField(default=False)

    def __str__(self):
        return self.title


class SemanticField(models.Model):
    dataset = models.ForeignKey(SemanticDataset, on_delete=models.CASCADE)
    key = models.SlugField(max_length=100)
    label = models.CharField(max_length=120)
    label_bn = models.CharField(max_length=120, blank=True)

    class Meta:
        abstract = True
        unique_together = [('dataset', 'key')]

    def __str__(self):
        return self.label


class SemanticParameter(SemanticField):
    source = models.CharField(max_length=12, choices=[
        ('scope', 'Authorized scope'), ('date', 'Date range'), ('filter', 'Question filter')
    ])


class SemanticColumn(SemanticField):
    kind = models.CharField(max_length=12, choices=[
        ('dimension', 'Dimension'), ('amount', 'Amount'), ('count', 'Count'), ('date', 'Date')
    ])


class SemanticMetric(SemanticField):
    operation = models.CharField(max_length=12, choices=[
        ('add', 'Add'), ('subtract', 'Subtract'), ('divide', 'Divide'), ('percent', 'Percentage')
    ])
    left = models.SlugField(max_length=100, help_text='Numeric output key')
    right = models.SlugField(max_length=100, help_text='Numeric output key')

    def clean(self):
        super().clean()
        if self.dataset_id:
            numeric = self.dataset.semanticcolumn_set.filter(kind__in=['amount', 'count'])
            if not {self.left, self.right} <= set(numeric.values_list('key', flat=True)):
                raise ValidationError('Save both numeric columns before configuring this formula.')
            if self.dataset.semanticcolumn_set.filter(key=self.key).exists():
                raise ValidationError('Metric key already used by a column.')


class SemanticSynonym(models.Model):
    dataset = models.ForeignKey(SemanticDataset, on_delete=models.CASCADE)
    term = models.CharField(max_length=120)
    target = models.SlugField(max_length=100, help_text='Column or metric key')

    class Meta:
        unique_together = [('dataset', 'term')]


class SemanticExample(models.Model):
    dataset = models.ForeignKey(SemanticDataset, on_delete=models.CASCADE)
    question = models.CharField(max_length=300)
